import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from shutil import which
from typing import Literal

from stellar_sdk import (
    Account,
    Keypair,
    StrKey,
    TransactionBuilder,
    TransactionEnvelope,
    scval,
    xdr,
)
from stellar_sdk.exceptions import BadSignatureError
from stellar_sdk.operation import InvokeHostFunction

from .artifacts import Deployment
from .automation_store import Kind
from .chain import TESTNET_PASSPHRASE, ChainReader, ChainStatus, code_key, instance_key
from .domain import Problem

ALIASES = {"indicator": "sertao-testnet-climate", "benefit": "sertao-testnet-benefits"}
MAX_FEE_STROOPS = 2_000_000
MAX_TX_LEDGER_AGE = 24
RETRYABLE_REJECTIONS = {
    xdr.TransactionResultCode.txBAD_SEQ: "operator_bad_sequence",
    xdr.TransactionResultCode.txINSUFFICIENT_FEE: "transaction_insufficient_fee",
    xdr.TransactionResultCode.txTOO_LATE: "transaction_expired",
}
PERMANENT_REJECTIONS = {
    xdr.TransactionResultCode.txINSUFFICIENT_BALANCE: "operator_insufficient_test_xlm",
    xdr.TransactionResultCode.txNO_ACCOUNT: "operator_account_missing",
    xdr.TransactionResultCode.txBAD_AUTH: "operator_authentication_failed",
    xdr.TransactionResultCode.txBAD_AUTH_EXTRA: "operator_authentication_failed",
}


class CliSigner:
    def __init__(self, executable: str | None, config_dir: Path | None):
        self.executable = executable
        self.config_dir = config_dir

    @classmethod
    def from_env(cls) -> "CliSigner":
        local = os.getenv("LOCALAPPDATA")
        dedicated = Path(local) / "MangueBytes" / "sertao-oracle-ai" / "stellar" if local else None
        configured = os.getenv("SERTAO_STELLAR_CONFIG_DIR")
        return cls(os.getenv("SERTAO_STELLAR_CLI") or which("stellar"),
                   Path(configured) if configured else dedicated)

    def cli(self, *arguments: str, unsigned: str | None = None) -> str:
        if not self.executable or not self.config_dir or not self.config_dir.is_dir():
            raise Problem("operator_signer_unavailable")
        path = Path(self.executable).resolve()
        if not path.is_file():
            raise Problem("operator_signer_unavailable")
        child_env = {key: os.environ[key] for key in
                     ("SystemRoot", "WINDIR", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "TEMP", "TMP")
                     if key in os.environ}
        try:
            result = subprocess.run(
                [str(path), "--quiet", "--no-cache", "--config-dir", str(self.config_dir.resolve()), *arguments],
                input=unsigned, text=True, encoding="ascii", errors="replace", capture_output=True,
                timeout=12, check=False, env=child_env, cwd=self.config_dir.resolve(),
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise Problem("operator_signer_unavailable") from exc
        if result.returncode or len(result.stdout) > 128 * 1024:
            raise Problem("operator_signer_failed")
        return result.stdout.strip()

    def sign(self, kind: Kind, operator: str, unsigned: TransactionEnvelope) -> TransactionEnvelope:
        alias = ALIASES[kind]
        if self.cli("keys", "address", alias) != operator:
            raise Problem("operator_alias_mismatch")
        result = self.cli("tx", "sign", "--network-passphrase", TESTNET_PASSPHRASE, "--sign-with-key", alias,
                          unsigned=unsigned.to_xdr())
        try:
            signed = TransactionEnvelope.from_xdr(result, TESTNET_PASSPHRASE)
            signature, = signed.signatures
            if signed.hash() != unsigned.hash():
                raise ValueError("modified transaction")
            public_key = Keypair.from_public_key(operator)
            if signature.signature_hint != public_key.signature_hint():
                raise ValueError("incorrect signer")
            public_key.verify(unsigned.hash(), signature.signature)
        except (BadSignatureError, ValueError, AttributeError, TypeError, EOFError) as exc:
            raise Problem("operator_signature_invalid") from exc
        return signed


@dataclass(frozen=True)
class Submission:
    state: Literal["accepted", "retryable", "rejected", "ambiguous"]
    code: str


@dataclass(frozen=True)
class Receipt:
    state: Literal["SUCCESS", "FAILED", "NOT_FOUND"]
    ledger: int | None = None
    fee_stroops: int | None = None


def verify_roles(status: ChainStatus) -> None:
    target = status.deployment
    if ((status.admin, status.operators.climate, status.operators.benefits) !=
            (target.recorded_admin, target.recorded_climate, target.recorded_benefits)):
        raise Problem("artifact_operator_mismatch")


def verify_write_window(status: ChainStatus) -> None:
    if min(status.instance_live_until, status.wasm_live_until) <= status.ledger + MAX_TX_LEDGER_AGE + 5:
        raise Problem("contract_ttl_too_close")


class StellarWriter(ChainReader):
    def rpc(self, method: str, **params) -> dict:
        if method in ("getTransaction", "sendTransaction"):
            return self._rpc(method, **params)
        return super().rpc(method, **params)

    def funded_account(self, operator: str, fee: int) -> tuple[int, xdr.AccountEntry]:
        if not StrKey.is_valid_ed25519_public_key(operator):
            raise Problem("operator_invalid")
        public = Keypair.from_public_key(operator).xdr_account_id()
        key = xdr.LedgerKey(xdr.LedgerEntryType.ACCOUNT, account=xdr.LedgerKeyAccount(public))
        ledger, entries = self.ledger_entries(key)
        if key.to_xdr() not in entries:
            raise Problem("operator_account_missing")
        try:
            account = xdr.LedgerEntryData.from_xdr(entries[key.to_xdr()]["xdr"]).account
            if account is None or account.account_id != public:
                raise ValueError("unexpected account entry")
        except (KeyError, ValueError, AttributeError, TypeError, EOFError) as exc:
            raise Problem("rpc_decode_error") from exc
        extension = account.ext.v1
        sponsorship = extension.ext.v2 if extension else None
        sponsoring = sponsorship.num_sponsoring.uint32 if sponsorship else 0
        liabilities = extension.liabilities.selling.int64 if extension else 0
        # Reserve at least 1 XLM per entry and ignore sponsored releases for this preflight.
        reserve = (2 + account.num_sub_entries.uint32 + sponsoring) * 10_000_000
        if account.balance.int64 - liabilities - reserve < fee:
            raise Problem("operator_insufficient_test_xlm")
        return ledger, account

    def prepare(self, deployment: Deployment, kind: Kind, operator: str,
                args: list[xdr.SCVal], attempt: int) -> TransactionEnvelope:
        ledger, account = self.funded_account(operator, MAX_FEE_STROOPS)
        envelope = (TransactionBuilder(Account(operator, account.seq_num.sequence_number.int64), TESTNET_PASSPHRASE,
                                       base_fee=1_000 * 2**(attempt - 1))
                    .append_invoke_contract_function_op(deployment.contract_id, f"record_{kind}", args)
                    .set_timeout(120).set_ledger_bounds(0, ledger + MAX_TX_LEDGER_AGE).build())
        response = self.rpc("simulateTransaction", transaction=envelope.to_xdr(), authMode="record")
        if response.get("restorePreamble"):
            raise Problem("contract_state_requires_restore")
        if response.get("error"):
            raise Problem("write_simulation_failed")
        operation = envelope.transaction.operations[0]
        if not isinstance(operation, InvokeHostFunction):
            raise Problem("unexpected_write_operation")
        try:
            data = xdr.SorobanTransactionData.from_xdr(response["transactionData"])
            extension = data.ext.resource_ext
            if extension and extension.archived_soroban_entries:
                raise Problem("contract_state_requires_restore")
            result, = response["results"]
            encoded, = result["auth"]
            auth = xdr.SorobanAuthorizationEntry.from_xdr(encoded)
            root = auth.root_invocation
            if (auth.credentials.type != xdr.SorobanCredentialsType.SOROBAN_CREDENTIALS_SOURCE_ACCOUNT
                    or root.function.type != xdr.SorobanAuthorizedFunctionType.SOROBAN_AUTHORIZED_FUNCTION_TYPE_CONTRACT_FN
                    or root.function.contract_fn != operation.host_function.invoke_contract or root.sub_invocations):
                raise Problem("unexpected_write_authorization")
            write_key, = data.resources.footprint.read_write
            read_keys = data.resources.footprint.read_only
            if code_key(deployment.wasm_hash) not in read_keys or instance_key(deployment.contract_id) not in read_keys:
                raise Problem("unexpected_write_executable")
            contract_data = write_key.contract_data
            expected_key = xdr.SCVec([scval.to_symbol(kind.capitalize()), args[0]])
            if (contract_data is None or operation.host_function.invoke_contract is None
                    or contract_data.contract != operation.host_function.invoke_contract.contract_address
                    or contract_data.durability != xdr.ContractDataDurability.PERSISTENT
                    or contract_data.key.vec != expected_key):
                raise Problem("unexpected_write_footprint")
            minimum = response["minResourceFee"]
            if not isinstance(minimum, str) or not minimum.isascii() or not minimum.isdecimal():
                raise ValueError("invalid resource fee")
            fee = int(minimum)
            if fee <= 0 or fee != data.resource_fee.int64 or envelope.transaction.fee + fee > MAX_FEE_STROOPS:
                raise Problem("transaction_fee_out_of_bounds")
        except (KeyError, ValueError, TypeError, AttributeError, EOFError) as exc:
            raise Problem("rpc_decode_error") from exc
        operation.auth = [auth]
        envelope.transaction.soroban_data = data
        envelope.transaction.fee += fee
        return envelope

    def submit(self, envelope: TransactionEnvelope) -> Submission:
        response = self.rpc("sendTransaction", transaction=envelope.to_xdr())
        if response.get("hash") != envelope.hash_hex():
            return Submission("ambiguous", "transaction_hash_unverified")
        state = response.get("status")
        if state in ("PENDING", "DUPLICATE"):
            return Submission("accepted", "transaction_queued" if state == "PENDING" else "transaction_duplicate")
        if state != "ERROR":
            return Submission("ambiguous", "transaction_submission_uncertain")
        try:
            code = xdr.TransactionResult.from_xdr(response["errorResultXdr"]).result.code
        except (KeyError, ValueError, TypeError, AttributeError, EOFError):
            return Submission("ambiguous", "transaction_rejection_unverified")
        if code in RETRYABLE_REJECTIONS:
            return Submission("retryable", RETRYABLE_REJECTIONS[code])
        if code in PERMANENT_REJECTIONS:
            return Submission("rejected", PERMANENT_REJECTIONS[code])
        return Submission("ambiguous", "transaction_rejection_uncertain")

    def receipt(self, tx_hash: str) -> Receipt:
        response = self.rpc("getTransaction", hash=tx_hash)
        state = response.get("status")
        if state == "NOT_FOUND":
            return Receipt("NOT_FOUND")
        ledger = response.get("ledger")
        if state not in ("SUCCESS", "FAILED") or type(ledger) is not int or ledger <= 0:
            raise Problem("rpc_invalid_receipt")
        try:
            result = xdr.TransactionResult.from_xdr(response["resultXdr"])
            if (result.result.code == xdr.TransactionResultCode.txSUCCESS) != (state == "SUCCESS"):
                raise ValueError("unexpected transaction result")
        except (KeyError, ValueError, TypeError, AttributeError, EOFError) as exc:
            raise Problem("rpc_invalid_receipt") from exc
        fee = result.fee_charged.int64
        if not 0 < fee <= MAX_FEE_STROOPS:
            raise Problem("rpc_invalid_receipt")
        return Receipt(state, ledger, fee)
