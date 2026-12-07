import json

import pytest

from backend.app.artifacts import ArtifactResolver
from backend.app.domain import Problem


def climate(artifact):
    return artifact["networks"]["testnet"]["contracts"]["climate"]


@pytest.mark.parametrize("version", (1, 2))
def test_schema_versions_and_history(artifact, artifact_path, version):
    artifact["version"] = version
    if version == 2:
        climate(artifact)["history"] = [{"contractId": climate(artifact)["contractId"], "wasmHash": "cd" * 32,
                                         "deployedAt": "2024-12-01T00:00:00Z", "supersededAt": "2025-01-01T00:00:00Z",
                                         "upgradeType": "in-place", "reason": "upgrade"}]
    artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
    resolved = ArtifactResolver(artifact_path).resolve()
    assert resolved.schema_version == version
    assert len(resolved.history) == (1 if version == 2 else 0)


@pytest.mark.parametrize(("change", "error"), [
    (lambda doc: doc.update(version=True), "artifact_invalid"),
    (lambda doc: doc.update(version=3), "artifact_invalid"),
    (lambda doc: doc["networks"].update(mainnet=doc["networks"].pop("testnet")), "artifact_network_mismatch"),
    (lambda doc: climate(doc).update(contractId="C" * 56), "artifact_invalid"),
    (lambda doc: climate(doc).update(wasmHash="xx" * 32), "artifact_invalid"),
    (lambda doc: climate(doc).pop("contractId"), "artifact_invalid"),
    (lambda doc: doc["networks"]["testnet"]["contracts"].clear(), "artifact_contract_missing"),
])
def test_invalid_artifacts(artifact_path, artifact, change, error):
    change(artifact)
    artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
    with pytest.raises(Problem, match=error):
        ArtifactResolver(artifact_path).resolve()


def test_reload_fails_closed_then_accepts_a_new_revision(artifact_path, artifact):
    resolver = ArtifactResolver(artifact_path)
    first = resolver.resolve()
    artifact_path.unlink()
    with pytest.raises(Problem, match="artifact_missing"):
        resolver.resolve()
    artifact_path.write_text("{", encoding="utf-8")
    with pytest.raises(Problem, match="artifact_invalid"):
        resolver.resolve()
    assert resolver.last_good_revision == first.revision
    climate(artifact)["wasmHash"] = "bc" * 32
    artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
    assert resolver.resolve().revision != first.revision
    assert resolver.resolve().wasm_hash == "bc" * 32
