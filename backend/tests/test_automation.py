import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from stellar_sdk import (
    Account,
    Keypair,
    TransactionBuilder,
    TransactionEnvelope,
    scval,
    xdr,
)

from backend.app.artifacts import ArtifactResolver
from backend.app.automation import request_automation
from backend.app.automation_store import LEASE_SECONDS, Queue
from backend.app.chain import (
    RPC_URL,
    TESTNET_PASSPHRASE,
    ChainBenefit,
    ChainIndicator,
    ChainStatus,
    OnChainBenefit,
    OnChainIndicator,
    Operators,
    code_key,
    indicator_key,
    instance_key,
)
from backend.app.domain import POLICY, Problem, evaluate
from backend.app.main import Settings, create_app
from backend.app.stellar_writer import CliSigner, Receipt, StellarWriter, Submission
from backend.app.storage import Store
from backend.app.transport import decode_json
from backend.app.weather import normalize
from backend.app.worker import Worker


class MockChain:
    def __init__(self, artifacts, identities):
        self.artifacts = artifacts
        self.identities = identities
        self.signing_key = Keypair.random()
        self.records = {}
        self.receipts = {}
        self.sends = []
        self.preflight_error = None
        self.send_mode = "success"
        self.pending = None
        self.roles = Operators(climate=identities[1], benefits=identities[2])
        self.version = 1
        self.instance_live_until = 300

    def status(self):
        if self.preflight_error:
            raise Problem(self.preflight_error)
        return ChainStatus(deployment=self.artifacts.resolve(), protocol=30, ledger=123, version=self.version,
                           admin=self.identities[0], operators=self.roles,
                           instance_live_until=self.instance_live_until, wasm_live_until=300)

    def indicator(self, region_id, week):
        record = self.records.get("indicator")
        return ChainIndicator(deployment=self.artifacts.resolve(), state="present" if record else "absent",
                              indicator=record)

    def benefit(self, beneficiary_id, week):
        record = self.records.get("benefit")
        return ChainBenefit(deployment=self.artifacts.resolve(), state="present" if record else "absent",
                            benefit=record)

    def prepare(self, deployment, kind, operator, args, attempt):
        assert operator == (self.roles.climate if kind == "indicator" else self.roles.benefits)
        self.pending = kind
        return (TransactionBuilder(Account(operator, len(self.sends)), TESTNET_PASSPHRASE, base_fee=100)
                .append_invoke_contract_function_op(deployment.contract_id, f"record_{kind}", args)
                .set_timeout(120).build())

    def sign(self, kind, operator, envelope):
        envelope.sign(self.signing_key)
        return envelope

    def submit(self, envelope):
        kind = self.pending
        self.sends.append((kind, envelope.hash_hex()))
        if self.send_mode == "timeout":
            raise Problem("rpc_timeout")
        if self.send_mode == "crash":
            raise KeyboardInterrupt()
        if self.send_mode == "retryable":
            return Submission("retryable", "operator_bad_sequence")
        if self.send_mode == "ambiguous":
            return Submission("ambiguous", "transaction_submission_uncertain")
        self.confirm(kind, envelope.hash_hex())
        return Submission("accepted", "transaction_queued")

    def confirm(self, kind, tx_hash):
        self.records[kind] = self.expected[kind]
        self.receipts[tx_hash] = Receipt("SUCCESS", 130 + len(self.receipts), 25)

    def receipt(self, hash_value):
        return self.receipts.get(hash_value, Receipt("NOT_FOUND"))


@pytest.fixture
def scenario(tmp_path, artifact, artifact_path, identities, weather_body, week, region, clock):
    artifact["networks"]["testnet"]["contracts"]["climate"]["resolvedDeployArgs"]["operators"] = json.dumps(
        {"climate": identities[1], "benefits": identities[2]})
    artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
    artifacts = ArtifactResolver(artifact_path)
    store = Store(tmp_path / "demo.sqlite3")
    store.initialize()
    raw = json.dumps(weather_body).encode()
    snapshot = normalize(region, week, raw, decode_json(raw), clock())
    metrics, status, reasons = evaluate(week, snapshot.days)
    decision = store.record(region.id, week, status, reasons, "weather", metrics=metrics, snapshot=snapshot)
    queue = Queue(store)
    beneficiary = queue.enroll(region.id, clock(), "enroll")
    mock = MockChain(artifacts, identities)
    mock.expected = {
        "indicator": OnChainIndicator(rain_centi_mm=0, dry_days=7, risk="Severe", policy_version=1,
                                      evidence_ref=snapshot.evidence.sha256),
        "benefit": OnChainBenefit(region_id=region.id, amount=200, policy_version=1),
    }
    times = [clock()]
    worker = Worker(queue, mock, mock, lambda: times[0], lambda _: None)
    return SimpleNamespace(store=store, queue=queue, mock=mock, worker=worker, beneficiary=beneficiary,
                           artifact_path=artifact_path, artifacts=artifacts, decision=decision, week=week,
                           raw=raw, region=region, time=times, clock=clock)


def enqueue(s, decision_id=None, beneficiary_id=None):
    return request_automation(s.queue, s.artifacts, decision_id or s.decision.id,
                              beneficiary_id or s.beneficiary.id, s.time[0], "submit")


def test_confirmed_indicator_and_exactly_one_benefit(scenario):
    s = scenario
    job = enqueue(s)
    result = s.worker.run_once()
    assert [op.state for op in result.operations] == ["Confirmed", "Confirmed"]
    assert [op.ledger for op in result.operations] == [130, 131]
    assert [op.fee_stroops for op in result.operations] == [25, 25]
    assert [op.operator for op in result.operations] == [s.mock.roles.climate, s.mock.roles.benefits]
    assert [kind for kind, _ in s.mock.sends] == ["indicator", "benefit"]
    assert enqueue(s).id == job.id
    assert s.worker.run_once() is None
    history = s.queue.history(job.id, 50, 0).items
    assert [event.id for event in history] == sorted({event.id for event in history})
    assert [event.tx_hash for event in history if event.code == "intent_persisted_before_send"] == [
        tx for _, tx in s.mock.sends]
    assert s.queue.history(job.id, 1, 0).next_offset == 1


@pytest.mark.parametrize(("record_type", "matches", "expected", "sent"), [
    ("both", True, ["Reconciled", "Reconciled"], []),
    ("indicator", True, ["Reconciled", "Confirmed"], ["benefit"]),
    ("indicator", False, ["Blocked", "Pending"], []),
    ("benefit", False, ["Reconciled", "Blocked"], []),
])
def test_on_chain_reuse_and_conflicts(scenario, record_type, matches, expected, sent):
    s = scenario
    s.mock.records["indicator"] = s.mock.expected["indicator"]
    if record_type in ("both", "benefit"):
        s.mock.records["benefit"] = s.mock.expected["benefit"]
    if not matches:
        s.mock.records[record_type] = s.mock.expected[record_type].model_copy(update={"policy_version": 2})
    enqueue(s)
    assert [op.state for op in s.worker.run_once().operations] == expected
    assert [kind for kind, _ in s.mock.sends] == sent


def test_new_evidence_and_policy_keep_original_job(scenario):
    s = scenario
    initial = enqueue(s)
    response = json.loads(s.raw)
    response["daily"]["temperature_2m_max"][0] += 1
    raw = json.dumps(response).encode()
    snapshot = normalize(s.region, s.week, raw, decode_json(raw), s.clock())
    metrics, status, reasons = evaluate(s.week, snapshot.days)
    updated = s.store.record(s.region.id, s.week, status, reasons, "new", metrics=metrics, snapshot=snapshot)
    assert updated.id != initial.decision_id
    assert updated.evidence.sha256 != s.decision.evidence.sha256
    assert enqueue(s, updated.id).decision_id == initial.decision_id
    with s.store.connection() as db:
        policy = POLICY.model_copy(update={"version": 2})
        db.execute("INSERT INTO policies VALUES (?, ?)", (policy.version, policy.model_dump_json()))
        revision = db.execute("""INSERT INTO decisions
            (region_id, week_start, policy_version, input_key, snapshot_sha256, status, reasons, metrics,
             created_at, last_observed_at)
            SELECT region_id, week_start, 2, input_key, snapshot_sha256, status, reasons, metrics,
                   created_at, last_observed_at FROM decisions WHERE id = ?""", (updated.id,)).lastrowid
    assert enqueue(s, revision).model_dump() == initial.model_dump()


def test_lease_competition_and_expiration(scenario):
    s = scenario
    job = enqueue(s)
    with ThreadPoolExecutor(max_workers=2) as pool:
        leases = list(pool.map(lambda _: s.queue.claim(s.time[0]), range(2)))
    old, = [lease for lease in leases if lease]
    assert old.token != old.correlation_id
    s.time[0] += timedelta(seconds=LEASE_SECONDS + 1)
    new = s.queue.claim(s.time[0])
    assert new.job_id == old.job_id == job.id
    with pytest.raises(Problem, match="automation_lease_lost"):
        s.queue.guard(old, s.time[0])
    s.queue.release(old, s.time[0], 0)
    assert s.queue.claim(s.time[0]) is None


@pytest.mark.parametrize("mode", ["crash", "timeout", "ambiguous"])
def test_restart_and_uncertain_send_reconcile_without_resending(scenario, mode):
    s = scenario
    job = enqueue(s)
    s.mock.send_mode = mode
    if mode == "crash":
        with pytest.raises(KeyboardInterrupt):
            s.worker.run_once()
    else:
        s.worker.run_once()
    saved = s.queue.job(job.id).operations[0]
    assert saved.state == "Unknown"
    assert saved.tx_hash == s.mock.sends[0][1]
    s.time[0] += timedelta(seconds=LEASE_SECONDS)
    assert s.worker.run_once().operations[0].state == "Unknown"
    assert len(s.mock.sends) == 1
    s.mock.confirm("indicator", saved.tx_hash)
    s.mock.send_mode = "success"
    recovered = Worker(Queue(Store(s.store.path)), s.mock, s.mock, lambda: s.time[0], lambda _: None)
    s.time[0] += timedelta(seconds=LEASE_SECONDS)
    assert [op.state for op in recovered.run_once().operations] == ["Confirmed", "Confirmed"]
    assert [kind for kind, _ in s.mock.sends] == ["indicator", "benefit"]


def test_rpc_unavailable_does_not_erase_unknown_and_manual_review_never_sends(scenario):
    s = scenario
    job = enqueue(s)
    s.mock.send_mode = "timeout"
    s.worker.run_once()
    s.mock.preflight_error = "rpc_transport_error"
    for _ in range(5):
        s.time[0] += timedelta(seconds=LEASE_SECONDS)
        assert s.worker.run_once().operations[0].state == "Unknown"
    s.time[0] += timedelta(hours=1)
    assert s.worker.run_once() is None
    s.mock.preflight_error = None
    s.mock.confirm("indicator", s.mock.sends[0][1])
    result = s.worker.run_once(review_job=job.id)
    assert [op.state for op in result.operations] == ["Confirmed", "Pending"]
    assert len(s.mock.sends) == 1


def test_definitive_rejection_has_bounded_retries(scenario):
    s = scenario
    job = enqueue(s)
    s.mock.send_mode = "retryable"
    for step in range(5):
        s.time[0] += timedelta(seconds=120)
        result = s.worker.run_once()
        assert result.operations[0].attempts == step + 1
    assert result.operations[0].state == "Failed"
    assert s.worker.run_once() is None
    assert len([e for e in s.queue.history(job.id, 100, 0).items if e.code == "intent_persisted_before_send"]) == 5


@pytest.mark.parametrize("error", ["contract_state_requires_restore", "contract_instance_archived",
                                   "rpc_network_mismatch", "operator_insufficient_test_xlm"])
def test_preflight_safety_blocks(scenario, error):
    s = scenario
    enqueue(s)
    s.mock.preflight_error = error
    op = s.worker.run_once().operations[0]
    assert (op.state, op.code) == ("Blocked", error)
    assert not s.mock.sends


def test_wrong_operator_and_missing_signer(scenario):
    s = scenario
    enqueue(s)
    s.mock.roles.climate = Keypair.random().public_key
    assert s.worker.run_once().operations[0].code == "artifact_operator_mismatch"
    with pytest.raises(Problem, match="operator_signer_unavailable"):
        CliSigner(None, None).cli("keys", "address", "sertao-testnet-climate")


@pytest.mark.parametrize("during_sign", [False, True])
def test_artifact_change_stops_write(scenario, monkeypatch, during_sign):
    s = scenario
    enqueue(s)

    def change():
        old = s.artifact_path.read_text(encoding="utf-8")
        s.artifact_path.write_text(old + "\n", encoding="utf-8")

    if during_sign:
        original = s.mock.sign

        def sign(*args):
            envelope = original(*args)
            change()
            return envelope

        monkeypatch.setattr(s.mock, "sign", sign)
    else:
        change()
    operation = s.worker.run_once().operations[0]
    assert operation.code == ("artifact_changed_during_operation" if during_sign else "automation_artifact_changed")
    assert operation.state == ("Pending" if during_sign else "Blocked")
    assert not s.mock.sends


def test_maturity_eligibility_beneficiaries_and_raw_integrity(scenario):
    s = scenario
    for status in ("Blocked", "Ineligible"):
        metrics = s.decision.metrics if status == "Ineligible" else None
        snapshot = None
        if metrics:
            body = json.loads(s.raw)
            body["daily"]["precipitation_sum"] = [20] * 7
            raw = json.dumps(body).encode()
            snapshot = normalize(s.region, s.week, raw, decode_json(raw), s.clock())
            metrics, _, _ = evaluate(s.week, snapshot.days)
        bad = s.store.record(s.region.id, s.week, status, ["test"], status, metrics=metrics, snapshot=snapshot)
        with pytest.raises(Problem, match="decision_not_eligible"):
            enqueue(s, bad.id)
    with pytest.raises(Problem, match="beneficiary_not_found"):
        enqueue(s, beneficiary_id="f" * 64)
    wrong = s.queue.enroll(2612208, s.clock(), "other")
    with pytest.raises(Problem, match="beneficiary_region_or_program_mismatch"):
        enqueue(s, beneficiary_id=wrong.id)
    s.time[0] = s.clock() - timedelta(days=10)
    with pytest.raises(Problem, match="week_not_mature"):
        enqueue(s)
    s.time[0] = s.clock()
    with s.store.connection() as db:
        db.execute("UPDATE snapshots SET raw = ?", (s.raw + b" ",))
    with pytest.raises(Problem, match="decision_evidence_mismatch"):
        enqueue(s)


def test_phase04_sqlite_upgrade_preserves_original_tables(scenario):
    s = scenario
    with s.store.connection() as db:
        raw = db.execute("SELECT raw FROM snapshots").fetchone()[0]
        previous = db.execute("SELECT * FROM decisions").fetchone()
        for table in ("automation_events", "automation_operations", "automation_jobs", "demo_beneficiaries"):
            db.execute("DROP TABLE " + table)
        db.execute("PRAGMA user_version = 2")
    s.store.initialize()
    with s.store.connection() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 4
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("SELECT raw FROM snapshots").fetchone()[0] == raw
        assert db.execute("SELECT * FROM decisions").fetchone() == previous
        assert db.execute("SELECT count(*) FROM automation_jobs").fetchone()[0] == 0
    with sqlite3.connect(s.store.path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 4


def test_api_auth_limits_idempotency_and_no_gemini_calls(scenario):
    s = scenario
    token = "local-test-token-at-least-24-bytes"
    settings = Settings(sqlite_path=s.store.path, artifact_path=s.artifact_path, token=token, gemini_key="fixture")
    app = create_app(settings, transport=httpx.MockTransport(lambda _: pytest.fail("external request")), clock=s.clock)
    with TestClient(app) as client:
        headers = {"X-Local-Token": token}
        enroll = f"/api/v1/blockchain/beneficiaries/{s.region.id}"
        path = f"/api/v1/decisions/{s.decision.id}/automation"
        assert client.post(enroll).status_code == 401
        assert client.post(path, json={"beneficiary_id": s.beneficiary.id}).status_code == 401
        assert client.post(enroll, headers=headers).json()["id"] == s.beneficiary.id
        assert client.post(path, headers=headers, json={"beneficiary_id": "invalid"}).status_code == 422
        assert client.post(path, headers=headers, json={"beneficiary_id": s.beneficiary.id,
                                                         "amount": 3}).status_code == 422
        assert client.post(path, headers=headers, json={"beneficiary_id": "0" * 513}).status_code == 413
        queued = client.post(path, headers=headers, json={"beneficiary_id": s.beneficiary.id})
        assert queued.status_code == 202
        assert queued.json()["amount"] == 200
        key = queued.json()["id"]
        assert client.get(f"/api/v1/blockchain/automation/{key}").json() == queued.json()
        assert client.get("/api/v1/blockchain/automation/not-a-hex-id").status_code == 422


def test_signer_verifies_testnet_signature_and_rejects_other_operator(monkeypatch):
    key = Keypair.random()
    signer = CliSigner(None, None)
    unsigned = (TransactionBuilder(Account(key.public_key, 0), TESTNET_PASSPHRASE, base_fee=100)
                .append_bump_sequence_op(1).set_timeout(120).build())

    def cli(*args, unsigned=None):
        if unsigned is None:
            assert args == ("keys", "address", "sertao-testnet-climate")
            return key.public_key
        assert args == ("tx", "sign", "--network-passphrase", TESTNET_PASSPHRASE,
                        "--sign-with-key", "sertao-testnet-climate")
        signed = TransactionEnvelope.from_xdr(unsigned, TESTNET_PASSPHRASE)
        signed.sign(key)
        return signed.to_xdr()

    monkeypatch.setattr(signer, "cli", cli)
    assert signer.sign("indicator", key.public_key, unsigned).hash_hex() == unsigned.hash_hex()
    with pytest.raises(Problem, match="operator_alias_mismatch"):
        signer.sign("indicator", Keypair.random().public_key, unsigned)


def test_writer_rpc_is_testnet_only(artifact_path):
    def rpc(request):
        body = json.loads(request.content)
        assert str(request.url) == RPC_URL
        assert body["method"] == "getNetwork"
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"],
                                         "result": {"passphrase": "mainnet", "protocolVersion": 30}})

    with httpx.Client(transport=httpx.MockTransport(rpc)) as client:
        writer = StellarWriter(client, ArtifactResolver(artifact_path))
        with pytest.raises(Problem, match="rpc_network_mismatch"):
            writer.active_contract()
        with pytest.raises(ValueError, match="read-only"):
            writer.rpc("getHealth")


@pytest.mark.parametrize(("mode", "error"), [
    ("valid", None),
    ("restore", "contract_state_requires_restore"),
    ("archived", "contract_state_requires_restore"),
    ("different_key", "unexpected_write_footprint"),
    ("different_wasm", "unexpected_write_executable"),
    ("fee", "transaction_fee_out_of_bounds"),
])
def test_writer_simulation_scopes_authorization_and_writes(scenario, monkeypatch, mode, error):
    s = scenario
    deployment = s.artifacts.resolve()
    operator = s.mock.roles.climate
    key = indicator_key(s.region.id, s.week)

    def rpc(request):
        payload = json.loads(request.content)
        assert str(request.url) == RPC_URL
        assert payload["method"] == "simulateTransaction"
        assert payload["params"]["authMode"] == "record"
        envelope = TransactionEnvelope.from_xdr(payload["params"]["transaction"], TESTNET_PASSPHRASE)
        assert envelope.transaction.sequence == 6
        op, = envelope.transaction.operations
        invoke = op.host_function.invoke_contract
        assert invoke.function_name.sc_symbol == b"record_indicator"
        assert invoke.args == [key]
        entry = xdr.SorobanAuthorizationEntry(
            xdr.SorobanCredentials(xdr.SorobanCredentialsType.SOROBAN_CREDENTIALS_SOURCE_ACCOUNT),
            xdr.SorobanAuthorizedInvocation(xdr.SorobanAuthorizedFunction(
                xdr.SorobanAuthorizedFunctionType.SOROBAN_AUTHORIZED_FUNCTION_TYPE_CONTRACT_FN, contract_fn=invoke),
                []),
        )
        name = "Benefit" if mode == "different_key" else "Indicator"
        ledger_key = xdr.LedgerKey(xdr.LedgerEntryType.CONTRACT_DATA, contract_data=xdr.LedgerKeyContractData(
            invoke.contract_address, scval.to_vec([scval.to_symbol(name), key]), xdr.ContractDataDurability.PERSISTENT))
        ext = xdr.SorobanTransactionDataExt(1, xdr.SorobanResourcesExtV0([xdr.Uint32(0)])) if mode == "archived" else (
            xdr.SorobanTransactionDataExt(0))
        fee = 2_000_001 if mode == "fee" else 1_234
        wasm_hash = "ef" * 32 if mode == "different_wasm" else deployment.wasm_hash
        read_only = [instance_key(deployment.contract_id), code_key(wasm_hash)]
        data = xdr.SorobanTransactionData(ext, xdr.SorobanResources(
            xdr.LedgerFootprint(read_only, [ledger_key]), xdr.Uint32(1), xdr.Uint32(1), xdr.Uint32(1)), xdr.Int64(fee))
        result = {"transactionData": data.to_xdr(), "minResourceFee": str(fee),
                  "results": [{"auth": [entry.to_xdr()]}]}
        if mode == "restore":
            result["restorePreamble"] = {"minResourceFee": "25"}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": payload["id"], "result": result})

    with httpx.Client(transport=httpx.MockTransport(rpc)) as client:
        writer = StellarWriter(client, s.artifacts)
        monkeypatch.setattr(writer, "funded_account",
                            lambda *_: (123, SimpleNamespace(seq_num=xdr.SequenceNumber(xdr.Int64(5)))))
        if error:
            with pytest.raises(Problem, match=error):
                writer.prepare(deployment, "indicator", operator, [key], 1)
        else:
            envelope = writer.prepare(deployment, "indicator", operator, [key], 1)
            assert envelope.transaction.fee == 2_234
            assert len(envelope.transaction.operations[0].auth) == 1


def publish_successor(s, kind="in-place"):
    artifact = json.loads(s.artifact_path.read_text(encoding="utf-8"))
    contract = artifact["networks"]["testnet"]["contracts"]["climate"]
    contract["history"] = [{"contractId": contract["contractId"], "wasmHash": contract["wasmHash"],
                            "deployedAt": contract["deployedAt"], "supersededAt": "2025-02-01T00:00:00Z",
                            "reason": "upgrade", "upgradeType": kind}]
    contract["wasmHash"] = "cd" * 32
    contract["deployedAt"] = "2025-02-01T00:00:00Z"
    s.artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
    s.mock.version = 2


@pytest.mark.parametrize("pause", ["artifact_stale", "artifact_ahead_of_contract", "contract_ttl_too_close"])
def test_pending_job_waits_for_upgrade_and_reconciles_on_v2(scenario, pause):
    s = scenario
    job = enqueue(s)
    if pause == "contract_ttl_too_close":
        s.mock.instance_live_until = 140
    else:
        s.mock.preflight_error = pause
    result = s.worker.run_once()
    assert (result.operations[0].state, result.operations[0].code, result.operations[0].attempts) == ("Pending", pause, 0)
    assert s.mock.sends == []
    publish_successor(s)
    s.mock.preflight_error = None
    s.mock.instance_live_until = 300
    s.mock.records = s.mock.expected.copy()
    s.time[0] += timedelta(seconds=60)
    worker = Worker(Queue(Store(s.store.path)), s.mock, s.mock, lambda: s.time[0], lambda _: None)
    result = worker.run_once()
    assert [op.state for op in result.operations] == ["Reconciled", "Reconciled"]
    assert [op.execution_wasm_hash for op in result.operations] == ["cd" * 32] * 2
    assert result.id == job.id and result.artifact_revision == job.artifact_revision
    assert enqueue(s).id == job.id and s.mock.sends == []


def test_unknown_benefit_survives_restart_and_recovers_old_hash_on_v2(scenario):
    s = scenario
    job = enqueue(s)
    s.mock.records["indicator"] = s.mock.expected["indicator"]
    s.mock.send_mode = "timeout"
    original = s.worker.run_once().operations[1]
    assert original.state == "Unknown"
    assert original.execution_revision == job.artifact_revision
    original_history = s.queue.history(job.id, 100, 0).items
    s.mock.preflight_error = "artifact_stale"
    s.time[0] += timedelta(seconds=60)
    assert s.worker.run_once().operations[1].tx_hash == original.tx_hash
    publish_successor(s)
    s.mock.preflight_error = None
    s.mock.confirm("benefit", original.tx_hash)
    s.time[0] += timedelta(seconds=60)
    restarted = Worker(Queue(Store(s.store.path)), s.mock, s.mock, lambda: s.time[0], lambda _: None)
    settled = restarted.run_once().operations[1]
    assert (settled.state, settled.tx_hash, settled.execution_revision) == (
        "Confirmed", original.tx_hash, job.artifact_revision)
    assert s.mock.sends == [("benefit", original.tx_hash)]
    assert s.queue.history(job.id, 100, 0).items[:len(original_history)] == original_history


def test_new_contract_is_not_a_compatible_upgrade(scenario):
    s = scenario
    enqueue(s)
    publish_successor(s, kind="new-contract")
    assert s.worker.run_once().operations[0].code == "automation_artifact_changed"
    assert s.mock.sends == []


def test_wasm_change_during_write_simulation_pauses_without_signing(scenario, monkeypatch):
    s = scenario
    enqueue(s)

    def prepare(*args):
        s.mock.preflight_error = "artifact_stale"
        raise Problem("unexpected_write_executable")

    monkeypatch.setattr(s.mock, "prepare", prepare)
    operation = s.worker.run_once().operations[0]
    assert (operation.state, operation.code, operation.attempts, operation.tx_hash) == (
        "Pending", "artifact_stale", 0, None)
    assert not s.mock.sends


def test_phase05_migration_preserves_job_and_history(scenario):
    s = scenario
    job = enqueue(s)
    result = s.worker.run_once()
    history = s.queue.history(job.id, 100, 0).items
    with s.store.connection() as db:
        for table in ("automation_operations", "automation_events"):
            db.execute("ALTER TABLE " + table + " DROP COLUMN execution_revision")
            db.execute("ALTER TABLE " + table + " DROP COLUMN execution_wasm_hash")
        db.execute("PRAGMA user_version = 3")
    s.store.initialize()
    after = s.queue.job(job.id)
    assert after.id == result.id and after.wasm_hash == result.wasm_hash
    assert [op.tx_hash for op in after.operations] == [op.tx_hash for op in result.operations]
    assert all(op.execution_revision is None for op in after.operations)
    fields = {"execution_revision", "execution_wasm_hash"}
    assert [event.model_dump(exclude=fields) for event in s.queue.history(job.id, 100, 0).items] == [
        event.model_dump(exclude=fields) for event in history]


def test_worker_pauses_on_unreadable_revision_and_recovers_original_job(scenario):
    s = scenario
    job = enqueue(s)
    original = s.artifact_path.read_bytes()
    s.artifact_path.write_text("{", encoding="utf-8")
    state = s.worker.run_once().operations[0]
    assert (state.state, state.code, state.attempts) == ("Pending", "artifact_invalid", 0)
    assert not s.mock.sends
    s.artifact_path.write_bytes(original)
    s.time[0] += timedelta(seconds=60)
    assert s.worker.run_once().id == job.id
    assert len(s.mock.sends) == 2


def test_program_scope_applies_to_jobs_before_first_submission(scenario, artifact):
    s = scenario
    job = enqueue(s)
    worker = Worker(s.queue, s.mock, s.mock, lambda: s.time[0], lambda _: None,
                    program_contract=artifact["networks"]["testnet"]["contracts"]["climate"]["contractId"])
    assert worker.program_contract == job.contract_id
    from stellar_sdk import StrKey

    worker.program_contract = StrKey.encode_contract(bytes([91]) * 32)
    assert worker.run_once().operations[0].code == "program_contract_mismatch"
    assert not s.mock.sends


def test_sqlite_backup_restores_wal_with_decision_beneficiary_and_receipts(scenario, tmp_path):
    s = scenario
    with s.store.connection() as earlier:
        earlier.execute("BEGIN")
        assert earlier.execute("SELECT count(*) FROM automation_jobs").fetchone()[0] == 0
        job = enqueue(s)
        written = s.worker.run_once()
        assert written is not None
        assert earlier.execute("SELECT count(*) FROM automation_jobs").fetchone()[0] == 0
        wal = s.store.path.with_name(s.store.path.name + "-wal")
        assert wal.stat().st_size > 32
        restored = Store(tmp_path / "restored.sqlite3")
        with s.store.connection() as source, restored.connection() as copy:
            source.backup(copy)
            assert copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not copy.execute("PRAGMA foreign_key_check").fetchall()
            assert copy.execute("SELECT raw FROM snapshots").fetchone()[0] == s.raw

    restored.initialize()
    queue = Queue(restored)
    assert restored.decision(s.decision.id) == s.decision
    assert queue.beneficiary(s.beneficiary.id) == s.beneficiary
    assert queue.job(job.id) == written
    assert queue.history(job.id, 100, 0) == s.queue.history(job.id, 100, 0)
    restarted = Worker(queue, s.mock, s.mock, lambda: s.time[0], lambda _: None)
    assert restarted.run_once() is None
    assert len(s.mock.sends) == 2


def test_policy_definition_cannot_change_without_a_version(scenario):
    s = scenario
    with s.store.connection() as db:
        original = db.execute("SELECT definition FROM policies WHERE version = 1").fetchone()[0]
        policy = json.loads(original)
        policy["severe_max_rain_mm"] = "100"
        db.execute("UPDATE policies SET definition = ? WHERE version = 1", (json.dumps(policy),))
    with pytest.raises(RuntimeError, match="without a version increase"):
        s.store.initialize()
    with s.store.connection() as db:
        assert db.execute("SELECT raw FROM snapshots").fetchone()[0] == s.raw
        db.execute("UPDATE policies SET definition = ? WHERE version = 1", (original,))
    s.store.initialize()
    assert s.store.decision(s.decision.id) == s.decision
