from dataclasses import dataclass
from itertools import count
from typing import Any, Literal

import httpx
from pydantic import BaseModel
from stellar_sdk import (
    Account,
    Address,
    Keypair,
    Network,
    StrKey,
    TransactionBuilder,
    scval,
    xdr,
)

from .artifacts import ArtifactResolver, Deployment
from .domain import Problem, Risk, Week
from .transport import RemoteFailure, request_json

RPC_URL = "https://soroban-testnet.stellar.org"
TESTNET_PASSPHRASE = Network.TESTNET_NETWORK_PASSPHRASE
SUPPORTED_VERSIONS = (1, 2)


class Operators(BaseModel):
    climate: str
    benefits: str


class ChainStatus(BaseModel):
    deployment: Deployment
    protocol: int
    ledger: int
    instance_live_until: int
    wasm_live_until: int
    version: int
    admin: str
    operators: Operators


class OnChainIndicator(BaseModel):
    rain_centi_mm: int
    dry_days: int
    policy_version: int
    risk: Risk
    evidence_ref: str


class ChainIndicator(BaseModel):
    deployment: Deployment
    state: Literal["present", "absent"]
    indicator: OnChainIndicator | None


class OnChainBenefit(BaseModel):
    region_id: int
    amount: int
    policy_version: int


class ChainBenefit(BaseModel):
    deployment: Deployment
    state: Literal["present", "absent"]
    benefit: OnChainBenefit | None


def period_arg(week: Week) -> xdr.SCVal:
    return scval.to_struct({"start_day": scval.to_uint32(week.start_day), "end_day": scval.to_uint32(week.end_day)})


def indicator_key(region_id: int, week: Week) -> xdr.SCVal:
    return scval.to_struct({"region_id": scval.to_uint32(region_id), "period": period_arg(week)})


def benefit_key(beneficiary_id: str, week: Week) -> xdr.SCVal:
    return scval.to_struct({"beneficiary_id": scval.to_bytes(bytes.fromhex(beneficiary_id)), "period": period_arg(week)})


def instance_key(contract_id: str) -> xdr.LedgerKey:
    return xdr.LedgerKey(xdr.LedgerEntryType.CONTRACT_DATA, contract_data=xdr.LedgerKeyContractData(
        Address(contract_id).to_xdr_sc_address(), xdr.SCVal(xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE),
        xdr.ContractDataDurability.PERSISTENT,
    ))


def code_key(wasm_hash: str) -> xdr.LedgerKey:
    return xdr.LedgerKey(xdr.LedgerEntryType.CONTRACT_CODE,
                         contract_code=xdr.LedgerKeyContractCode(xdr.Hash(bytes.fromhex(wasm_hash))))


@dataclass(frozen=True)
class ActiveContract:
    deployment: Deployment
    protocol: int
    ledger: int
    instance_ttl: int
    wasm_ttl: int
    source: str


def public_account(value: object) -> str:
    if isinstance(value, Address) and StrKey.is_valid_ed25519_public_key(value.address):
        return value.address
    raise Problem("rpc_decode_error")


class ChainReader:
    def __init__(self, client: httpx.Client, artifacts: ArtifactResolver):
        self.client = client
        self.artifacts = artifacts
        self.request_ids = count(1)

    def rpc(self, method: str, **params: Any) -> dict:
        if method not in ("getNetwork", "getLedgerEntries", "simulateTransaction"):
            raise ValueError("RPC method is outside the read-only interface")
        return self._rpc(method, **params)

    def _rpc(self, method: str, **params: Any) -> dict:
        request_id = next(self.request_ids)
        try:
            _, response = request_json(self.client, "POST", RPC_URL, max_bytes=512 * 1024,
                                       json={"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
        except RemoteFailure as exc:
            raise Problem(f"rpc_{exc.code}") from exc
        if response.get("id") != request_id or response.get("jsonrpc") != "2.0":
            raise Problem("rpc_invalid_response")
        if "error" in response:
            raise Problem("rpc_error")
        result = response.get("result")
        if not isinstance(result, dict):
            raise Problem("rpc_invalid_response")
        return result

    def ledger_entries(self, *keys: xdr.LedgerKey) -> tuple[int, dict[str, dict]]:
        encoded_keys = [key.to_xdr() for key in keys]
        result = self.rpc("getLedgerEntries", keys=encoded_keys)
        entries, ledger = result.get("entries", []), result.get("latestLedger")
        if not isinstance(entries, list) or type(ledger) is not int or ledger <= 0:
            raise Problem("rpc_invalid_response")
        indexed = {}
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("key") not in encoded_keys or entry["key"] in indexed:
                raise Problem("rpc_invalid_response")
            indexed[entry["key"]] = entry
        return ledger, indexed

    def active_contract(self) -> ActiveContract:
        deployment = self.artifacts.resolve()
        network = self.rpc("getNetwork")
        if network.get("passphrase") != TESTNET_PASSPHRASE:
            raise Problem("rpc_network_mismatch")
        protocol = network.get("protocolVersion")
        if type(protocol) is not int or protocol < 26:
            raise Problem("rpc_protocol_incompatible")
        contract_key = instance_key(deployment.contract_id)
        wasm_key = code_key(deployment.wasm_hash)
        ledger, entries = self.ledger_entries(contract_key, wasm_key)
        instance = entries.get(contract_key.to_xdr())
        if instance is None:
            if deployment.recorded_admin:
                public_id = Keypair.from_public_key(deployment.recorded_admin).xdr_account_id()
                _, accounts = self.ledger_entries(xdr.LedgerKey(xdr.LedgerEntryType.ACCOUNT,
                                                               account=xdr.LedgerKeyAccount(public_id)))
                if not accounts:
                    raise Problem("testnet_reset_suspected")
                self.probe_restoration(deployment, deployment.recorded_admin)
            raise Problem("contract_instance_inaccessible")
        instance_ttl = instance.get("liveUntilLedgerSeq")
        if type(instance_ttl) is not int:
            raise Problem("rpc_invalid_response")
        if instance_ttl < ledger:
            raise Problem("contract_instance_archived")
        try:
            data = xdr.LedgerEntryData.from_xdr(instance["xdr"]).contract_data
            entry = data.val.instance if data else None
            if entry is None or entry.executable.wasm_hash is None or entry.storage is None:
                raise ValueError("invalid contract instance")
            code = entry.executable.wasm_hash.hash.hex()
            admin_key = scval.to_vec([scval.to_symbol("Admin")])
            admin_value, = (item.val for item in entry.storage.sc_map if item.key == admin_key)
            source = public_account(scval.to_native(admin_value))
        except (KeyError, ValueError, TypeError, AttributeError, EOFError) as exc:
            raise Problem("rpc_decode_error") from exc
        if code != deployment.wasm_hash:
            raise Problem("artifact_ahead_of_contract" if deployment.upgraded_from(code) else "artifact_stale")
        wasm = entries.get(wasm_key.to_xdr())
        if wasm is None:
            self.probe_restoration(deployment, source)
            raise Problem("contract_wasm_inaccessible")
        wasm_ttl = wasm.get("liveUntilLedgerSeq")
        if type(wasm_ttl) is not int:
            raise Problem("rpc_invalid_response")
        if wasm_ttl < ledger:
            raise Problem("contract_wasm_archived")
        return ActiveContract(deployment, protocol, ledger, instance_ttl, wasm_ttl, source)

    def probe_restoration(self, deployment: Deployment, source: str) -> None:
        try:
            self.simulate(deployment, source, "version")
        except Problem as exc:
            if exc.code != "contract_simulation_failed":
                raise

    def simulate(self, deployment: Deployment, source: str, method: str,
                 arguments: list[xdr.SCVal] | None = None) -> xdr.SCVal:
        if method not in ("version", "get_admin", "get_operators", "get_contract_info", "get_indicator", "get_benefit"):
            raise ValueError("contract method is outside the read-only interface")
        unsigned = (TransactionBuilder(Account(source, 0), TESTNET_PASSPHRASE, base_fee=100)
                    .append_invoke_contract_function_op(deployment.contract_id, method, arguments)
                    .set_timeout(30).build())
        response = self.rpc("simulateTransaction", transaction=unsigned.to_xdr())
        if response.get("restorePreamble"):
            raise Problem("contract_state_requires_restore")
        if response.get("error"):
            raise Problem("contract_simulation_failed")
        try:
            data = xdr.SorobanTransactionData.from_xdr(response["transactionData"])
            extension = data.ext.resource_ext
            if extension and extension.archived_soroban_entries:
                raise Problem("contract_state_requires_restore")
            if data.resources.footprint.read_write:
                raise Problem("unexpected_simulation_write")
            result, = response["results"]
            if result.get("auth"):
                raise Problem("unexpected_read_authorization")
            return xdr.SCVal.from_xdr(result["xdr"])
        except (KeyError, ValueError, TypeError, AttributeError, EOFError) as exc:
            raise Problem("rpc_decode_error") from exc

    def ensure_revision(self, active: ActiveContract) -> None:
        if self.artifacts.resolve().revision != active.deployment.revision:
            raise Problem("artifact_changed_during_read")
        current = self.active_contract()
        if (current.deployment.revision != active.deployment.revision
                or self.artifacts.resolve().revision != active.deployment.revision):
            raise Problem("artifact_changed_during_read")

    def contract_version(self, active: ActiveContract) -> int:
        version_xdr = self.simulate(active.deployment, active.source, "version")
        if version_xdr.type != xdr.SCValType.SCV_U32 or version_xdr.u32 is None:
            raise Problem("contract_version_incompatible")
        version = version_xdr.u32.uint32
        if version not in SUPPORTED_VERSIONS:
            raise Problem("contract_version_incompatible")
        return version

    def status(self) -> ChainStatus:
        active = self.active_contract()
        deployment = active.deployment
        version = self.contract_version(active)
        try:
            if version == 1:
                admin = public_account(scval.to_native(self.simulate(deployment, active.source, "get_admin")))
                operators = scval.to_native(self.simulate(deployment, active.source, "get_operators"))
            else:
                info = scval.to_native(self.simulate(deployment, active.source, "get_contract_info"))
                if (not isinstance(info, dict) or set(info) != {"admin", "operators", "version"}
                        or type(info["version"]) is not int or info["version"] != version):
                    raise Problem("contract_info_inconsistent")
                admin = public_account(info["admin"])
                operators = info["operators"]
        except (ValueError, TypeError, AttributeError) as exc:
            raise Problem("rpc_decode_error") from exc
        if not isinstance(operators, dict) or set(operators) != {"climate", "benefits"}:
            raise Problem("rpc_decode_error")
        climate, benefits = public_account(operators["climate"]), public_account(operators["benefits"])
        if len({admin, climate, benefits}) != 3 or admin != active.source:
            raise Problem("contract_roles_inconsistent")
        recorded = (deployment.recorded_admin, deployment.recorded_climate, deployment.recorded_benefits)
        if any(expected is not None and expected != actual
               for expected, actual in zip(recorded, (admin, climate, benefits), strict=True)):
            raise Problem("artifact_operator_mismatch")
        self.ensure_revision(active)
        return ChainStatus(deployment=active.deployment, protocol=active.protocol, ledger=active.ledger,
                           instance_live_until=active.instance_ttl, wasm_live_until=active.wasm_ttl,
                           version=version, admin=admin, operators=Operators(climate=climate, benefits=benefits))

    def indicator(self, region_id: int, week: Week) -> ChainIndicator:
        active = self.active_contract()
        self.contract_version(active)
        result = self.simulate(active.deployment, active.source, "get_indicator", [indicator_key(region_id, week)])
        self.ensure_revision(active)
        if result.type == xdr.SCValType.SCV_VOID:
            return ChainIndicator(deployment=active.deployment, state="absent", indicator=None)
        try:
            record = scval.to_native(result)
        except (ValueError, TypeError, AttributeError) as exc:
            raise Problem("rpc_decode_error") from exc
        if not isinstance(record, dict) or set(record) != {"rain_centi_mm", "dry_days", "policy_version", "risk", "evidence_ref"}:
            raise Problem("rpc_decode_error")
        evidence = record["evidence_ref"]
        risk = record["risk"]
        if (not isinstance(evidence, bytes) or len(evidence) != 32 or not any(evidence)
                or not isinstance(risk, list) or len(risk) != 1 or risk[0] not in ("Low", "Moderate", "High", "Severe")
                or type(record["rain_centi_mm"]) is not int or not 0 <= record["rain_centi_mm"] <= 1_000_000
                or type(record["dry_days"]) is not int or not 0 <= record["dry_days"] <= 7
                or type(record["policy_version"]) is not int or record["policy_version"] < 1):
            raise Problem("rpc_decode_error")
        record["evidence_ref"] = evidence.hex()
        record["risk"] = risk[0]
        return ChainIndicator(deployment=active.deployment, state="present", indicator=OnChainIndicator(**record))

    def benefit(self, beneficiary_id: str, week: Week) -> ChainBenefit:
        active = self.active_contract()
        self.contract_version(active)
        result = self.simulate(active.deployment, active.source, "get_benefit", [benefit_key(beneficiary_id, week)])
        self.ensure_revision(active)
        if result.type == xdr.SCValType.SCV_VOID:
            return ChainBenefit(deployment=active.deployment, state="absent", benefit=None)
        try:
            record = scval.to_native(result)
        except (ValueError, TypeError, AttributeError, EOFError) as exc:
            raise Problem("rpc_decode_error") from exc
        if (not isinstance(record, dict) or set(record) != {"region_id", "amount", "policy_version"}
                or any(type(value) is not int for value in record.values())
                or not 1 <= record["region_id"] <= 2**32 - 1
                or not 1 <= record["amount"] <= 1_000_000
                or not 1 <= record["policy_version"] <= 2**32 - 1):
            raise Problem("rpc_decode_error")
        return ChainBenefit(deployment=active.deployment, state="present", benefit=OnChainBenefit(**record))
