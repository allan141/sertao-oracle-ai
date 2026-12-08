import json

import httpx
import pytest
from fastapi.testclient import TestClient
from stellar_sdk import Address, Network, TransactionEnvelope, scval, xdr

from backend.app.artifacts import ArtifactResolver
from backend.app.chain import ChainReader
from backend.app.domain import Problem
from backend.app.main import Settings, create_app


@pytest.fixture
def rpc_fixture(artifact, identities):
    contract = artifact["networks"]["testnet"]["contracts"]["climate"]
    wasm_hash = xdr.Hash(bytes.fromhex(contract["wasmHash"]))
    extend = xdr.ExtensionPoint(0)
    instance = xdr.SCContractInstance(
        xdr.ContractExecutable(xdr.ContractExecutableType.CONTRACT_EXECUTABLE_WASM, wasm_hash=wasm_hash),
        xdr.SCMap([xdr.SCMapEntry(scval.to_vec([scval.to_symbol("Admin")]), scval.to_address(identities[0]))]),
    )
    instance_data = xdr.LedgerEntryData(xdr.LedgerEntryType.CONTRACT_DATA, contract_data=xdr.ContractDataEntry(
        extend, Address(contract["contractId"]).to_xdr_sc_address(),
        xdr.SCVal(xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE), xdr.ContractDataDurability.PERSISTENT,
        xdr.SCVal(xdr.SCValType.SCV_CONTRACT_INSTANCE, instance=instance),
    ))
    options = {}
    methods = []

    def respond(request):
        body = json.loads(request.content)
        method = body["method"]
        methods.append(method)
        assert request.url.host == "soroban-testnet.stellar.org"
        if options.get("rpc_error"):
            return httpx.Response(502)
        if method == "getNetwork":
            result = {"protocolVersion": options.get("protocol", 30),
                      "passphrase": options.get("passphrase", Network.TESTNET_NETWORK_PASSPHRASE)}
        elif method == "getLedgerEntries":
            keys = body["params"]["keys"]
            entries = []
            if len(keys) == 2 and not options.get("missing_instance"):
                instance.executable.wasm_hash = xdr.Hash(bytes.fromhex(options.get("wasm_hash", contract["wasmHash"])))
                entries = [{"key": keys[0], "xdr": instance_data.to_xdr(), "liveUntilLedgerSeq": options.get("ttl", 500)}]
                if not options.get("missing_wasm"):
                    entries.append({"key": keys[1], "liveUntilLedgerSeq": 550})
            result = {"latestLedger": 100, "entries": entries}
        else:
            assert method == "simulateTransaction"
            envelope = TransactionEnvelope.from_xdr(body["params"]["transaction"], Network.TESTNET_NETWORK_PASSPHRASE)
            assert not envelope.signatures
            function = envelope.transaction.operations[0].host_function.invoke_contract.function_name.sc_symbol.decode()
            version = options.get("version", 1)
            operators = scval.to_struct({"climate": scval.to_address(options.get("climate", identities[1])),
                                         "benefits": scval.to_address(identities[2])})
            admin = scval.to_address(identities[0])
            value = {"version": scval.to_uint32(version), "get_admin": admin, "get_operators": operators,
                     "get_contract_info": scval.to_struct({"version": scval.to_uint32(options.get("info_version", version)),
                                                           "admin": admin, "operators": operators}),
                     "get_indicator": xdr.SCVal(xdr.SCValType.SCV_VOID),
                     "get_benefit": scval.to_struct({"region_id": scval.to_uint32(2611101), "amount": scval.to_int128(200),
                                                     "policy_version": scval.to_uint32(1)})}[function]
            ext = xdr.SorobanTransactionDataExt(0)
            if options.get("archived"):
                ext = xdr.SorobanTransactionDataExt(1, xdr.SorobanResourcesExtV0([xdr.Uint32(0)]))
            data = xdr.SorobanTransactionData(ext, xdr.SorobanResources(xdr.LedgerFootprint([], []),
                                                                      xdr.Uint32(100), xdr.Uint32(0), xdr.Uint32(0)), xdr.Int64(100))
            result = {"transactionData": data.to_xdr(), "results": [{"xdr": value.to_xdr(), "auth": []}]}
            if options.get("bad_xdr"):
                result["results"][0]["xdr"] = "broken"
            if options.get("simulation_error"):
                result = {"error": "host error"}
            if callback := options.get("during_simulation"):
                callback(function)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})

    return options, methods, httpx.MockTransport(respond)


def test_reads_roles_and_explicit_absence(rpc_fixture, artifact_path, identities, region, week):
    _, methods, transport = rpc_fixture
    with httpx.Client(transport=transport) as client:
        reader = ChainReader(client, ArtifactResolver(artifact_path))
        status = reader.status()
        assert (status.admin, status.operators.climate, status.operators.benefits) == tuple(identities)
        assert (status.version, status.protocol, status.instance_live_until) == (1, 30, 500)
        result = reader.indicator(region.id, week)
        assert result.state == "absent" and result.indicator is None
    assert set(methods) == {"getNetwork", "getLedgerEntries", "simulateTransaction"}


@pytest.mark.parametrize(("option", "value", "code"), [
    ("passphrase", "wrong", "rpc_network_mismatch"),
    ("protocol", 25, "rpc_protocol_incompatible"),
    ("rpc_error", True, "rpc_http_error"),
    ("missing_instance", True, "testnet_reset_suspected"),
    ("ttl", 99, "contract_instance_archived"),
    ("missing_wasm", True, "contract_wasm_inaccessible"),
    ("archived", True, "contract_state_requires_restore"),
    ("simulation_error", True, "contract_simulation_failed"),
    ("bad_xdr", True, "rpc_decode_error"),
])
def test_lookup_errors_never_become_absence(rpc_fixture, artifact_path, region, week, option, value, code):
    options, _, transport = rpc_fixture
    options[option] = value
    with httpx.Client(transport=transport) as client, pytest.raises(Problem, match=code):
        ChainReader(client, ArtifactResolver(artifact_path)).indicator(region.id, week)


def test_detects_stale_wasm_hash(rpc_fixture, artifact, artifact_path):
    options, _, transport = rpc_fixture
    options["wasm_hash"] = "ab" * 32
    artifact["networks"]["testnet"]["contracts"]["climate"]["wasmHash"] = "cd" * 32
    artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
    with httpx.Client(transport=transport) as client, pytest.raises(Problem, match="artifact_stale"):
        ChainReader(client, ArtifactResolver(artifact_path)).status()


def upgrade_artifact(artifact, artifact_path, identities):
    contract = artifact["networks"]["testnet"]["contracts"]["climate"]
    contract["history"] = [{"contractId": contract["contractId"], "wasmHash": contract["wasmHash"],
                            "deployedAt": contract["deployedAt"], "supersededAt": "2025-02-01T00:00:00Z",
                            "reason": "upgrade", "upgradeType": "in-place"}]
    contract["wasmHash"] = "cd" * 32
    contract["deployedAt"] = "2025-02-01T00:00:00Z"
    contract["resolvedDeployArgs"]["operators"] = json.dumps({"climate": identities[1], "benefits": identities[2]})
    artifact_path.write_text(json.dumps(artifact), encoding="utf-8")


def test_api_reads_v1_pauses_on_live_v2_then_reloads_without_restart(
    rpc_fixture, artifact, artifact_path, identities, tmp_path,
):
    options, _, transport = rpc_fixture
    options["wasm_hash"] = "ab" * 32
    settings = Settings(tmp_path / "upgrade.sqlite3", artifact_path)
    app = create_app(settings, transport=transport)
    status = "/api/v1/blockchain/status"
    indicator = "/api/v1/blockchain/indicators/2611101?week_start=2025-01-06"
    with TestClient(app) as client:
        before = client.get(status).json()
        assert before["version"] == 1
        options.update(version=2, wasm_hash="cd" * 32)
        assert client.get(status).json()["detail"]["code"] == "artifact_stale"
        assert client.get(indicator).json()["detail"]["code"] == "artifact_stale"
        assert client.get("/api/v1/decisions").status_code == 200
        upgrade_artifact(artifact, artifact_path, identities)
        after = client.get(status).json()
        assert after["version"] == 2
        assert after["deployment"]["contract_id"] == before["deployment"]["contract_id"]
        assert client.get(indicator).json()["state"] == "absent"
    with TestClient(create_app(settings, transport=transport)) as client:
        assert client.get(status).json() == after


def test_artifact_ahead_and_operator_divergence(rpc_fixture, artifact, artifact_path, identities, week):
    options, _, transport = rpc_fixture
    options["wasm_hash"] = "ab" * 32
    upgrade_artifact(artifact, artifact_path, identities)
    with httpx.Client(transport=transport) as client:
        reader = ChainReader(client, ArtifactResolver(artifact_path))
        with pytest.raises(Problem, match="artifact_ahead_of_contract"):
            reader.benefit("ac" * 32, week)
        options.update(version=2, wasm_hash="cd" * 32, climate=identities[0])
        with pytest.raises(Problem, match="contract_roles_inconsistent"):
            reader.status()
        encoded = artifact["networks"]["testnet"]["contracts"]["climate"]["resolvedDeployArgs"]
        encoded["operators"] = json.dumps({"climate": identities[2], "benefits": identities[1]})
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
        options["climate"] = identities[1]
        with pytest.raises(Problem, match="artifact_operator_mismatch"):
            reader.status()


def test_ledger_or_artifact_change_during_simulation(rpc_fixture, artifact, artifact_path, identities, region, week):
    options, _, transport = rpc_fixture
    options["wasm_hash"] = "ab" * 32
    with httpx.Client(transport=transport) as client:
        reader = ChainReader(client, ArtifactResolver(artifact_path))
        options["during_simulation"] = lambda method: options.update(wasm_hash="cd" * 32) if method == "get_indicator" else None
        with pytest.raises(Problem, match="artifact_stale"):
            reader.indicator(region.id, week)
        options["wasm_hash"] = "ab" * 32

        def publish(method):
            if method == "get_indicator":
                upgrade_artifact(artifact, artifact_path, identities)

        options["during_simulation"] = publish
        with pytest.raises(Problem, match="artifact_changed_during_read"):
            reader.indicator(region.id, week)


def test_unsupported_version_and_inconsistent_v2_aggregate(rpc_fixture, artifact_path, week):
    options, _, transport = rpc_fixture
    with httpx.Client(transport=transport) as client:
        reader = ChainReader(client, ArtifactResolver(artifact_path))
        options["version"] = 3
        with pytest.raises(Problem, match="contract_version_incompatible"):
            reader.benefit("ac" * 32, week)
        options.update(version=2, info_version=1)
        with pytest.raises(Problem, match="contract_info_inconsistent"):
            reader.status()
