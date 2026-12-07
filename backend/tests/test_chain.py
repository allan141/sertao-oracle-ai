import json

import httpx
import pytest
from stellar_sdk import Address, Network, TransactionEnvelope, scval, xdr

from backend.app.artifacts import ArtifactResolver
from backend.app.chain import ChainReader
from backend.app.domain import Problem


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
                entries = [{"key": keys[0], "xdr": instance_data.to_xdr(), "liveUntilLedgerSeq": options.get("ttl", 500)}]
                if not options.get("missing_wasm"):
                    entries.append({"key": keys[1], "liveUntilLedgerSeq": 550})
            result = {"latestLedger": 100, "entries": entries}
        else:
            assert method == "simulateTransaction"
            envelope = TransactionEnvelope.from_xdr(body["params"]["transaction"], Network.TESTNET_NETWORK_PASSPHRASE)
            assert not envelope.signatures
            function = envelope.transaction.operations[0].host_function.invoke_contract.function_name.sc_symbol.decode()
            value = {"version": scval.to_uint32(1), "get_admin": scval.to_address(identities[0]),
                     "get_operators": scval.to_struct({"climate": scval.to_address(identities[1]),
                                                       "benefits": scval.to_address(identities[2])}),
                     "get_indicator": xdr.SCVal(xdr.SCValType.SCV_VOID)}[function]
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
    _, _, transport = rpc_fixture
    artifact["networks"]["testnet"]["contracts"]["climate"]["wasmHash"] = "cd" * 32
    artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
    with httpx.Client(transport=transport) as client, pytest.raises(Problem, match="artifact_stale"):
        ChainReader(client, ArtifactResolver(artifact_path)).status()
