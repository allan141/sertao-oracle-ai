"""Validate committed public deployment metadata and detect likely secret material."""

import argparse
import json
import os
import re
import subprocess
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

from backend.app.artifacts import ArtifactResolver, published_program_contract

ROOT = Path(__file__).resolve().parents[1]
SIGNATURES = {
    "api-key": rb"\bAIza[A-Za-z0-9_-]{35}\b",
    "github-token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b",
    "stellar-seed": rb"\bS[A-Z2-7]{55}\b",
    "private-key": rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----",
}
SENSITIVE_ENV = ("GEMINI_API_KEY", "BACKEND_LOCAL_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")


def git(*arguments: str, stdin: bytes | None = None) -> bytes:
    return subprocess.run(["git", *arguments], input=stdin, stdout=subprocess.PIPE, check=True, cwd=ROOT).stdout


def sensitive_path(name: str) -> bool:
    path = PurePosixPath(name.lower())
    if path.name == ".env.example":
        return False
    return (
        bool({"target", "secrets", "identity", ".venv", "node_modules"} & set(path.parts[:-1]))
        or path.name == ".env" or path.name.startswith(".env.")
        or path.name in {".envrc", ".npmrc", ".pypirc", "credentials.json"}
        or bool(re.search(r"\.(?:db|sqlite3?)(?:-|$)", path.name))
        or path.suffix in {".key", ".pem", ".pfx", ".p12", ".log"}
    )


def local_values() -> set[bytes]:
    values = {os.environ[key].encode() for key in SENSITIVE_ENV if os.environ.get(key)}
    path = ROOT / ".env"
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            if key.strip().removeprefix("export ") in SENSITIVE_ENV:
                values.add(value.strip().strip("\"'").encode())
    return {value for value in values if len(value) >= 24}


def inspect(data: bytes, label: str, values: set[bytes]) -> Iterable[str]:
    if b"\0" not in data:
        for rule, pattern in SIGNATURES.items():
            if re.search(pattern, data):
                yield f"{label}: {rule}"
    if any(value in data for value in values):
        yield f"{label}: matches a configured local credential"


def history_blobs() -> Iterable[tuple[str, bytes]]:
    listed = git("rev-list", "--objects", "--no-object-names", "HEAD")
    objects = git("cat-file", "--batch", stdin=listed)
    pos = 0
    while pos < len(objects):
        end = objects.index(b"\n", pos)
        identity, kind, size = objects[pos:end].split()
        count = int(size)
        pos = end + 1
        if kind == b"blob":
            yield "Git object " + identity.decode("ascii"), objects[pos:pos + count]
        pos += count + 1


def validate_artifacts() -> None:
    artifact = ArtifactResolver(ROOT / "caatinga.artifacts.json").resolve()
    old = json.loads((ROOT / "deployments/testnet-climate-v1.json").read_bytes())
    current = json.loads((ROOT / "deployments/testnet-climate-v2.json").read_bytes())
    release_hash = current["versions"]["after"]["wasm_sha256"]
    public_roles = current["roles"]
    roles = (public_roles["admin"], public_roles["operators"]["climate"], public_roles["operators"]["benefits"])
    checks = (
        current["network"] == "testnet",
        artifact.contract_id == published_program_contract() == current["contract_id"],
        artifact.wasm_hash == release_hash,
        artifact.upgraded_from(old["wasmSha256"]),
        (artifact.recorded_admin, artifact.recorded_climate, artifact.recorded_benefits) == roles,
        old["readResults"]["admin"] == roles[0],
        old["readResults"]["operators"] == public_roles["operators"],
        len(set(roles)) == 3,
        current["versions"]["before"]["logical"] == 1 and current["versions"]["after"]["logical"] == 2,
    )
    if not all(checks):
        raise SystemExit("Caatinga metadata disagrees with the published in-place deployment.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true")
    parser.add_argument("--compare-local-environment", action="store_true")
    args = parser.parse_args()
    values = local_values() if args.compare_local_environment else set()
    findings = []
    files = git("ls-files", "-z").decode().split("\0")
    for name in filter(None, files):
        if sensitive_path(name):
            findings.append(f"{name}: forbidden tracked path")
        else:
            findings.extend(inspect((ROOT / name).read_bytes(), name, values))
    if args.history:
        for name in git("log", "--format=", "--name-only", "-z", "HEAD").decode().split("\0"):
            if name.strip() and sensitive_path(name.strip()):
                findings.append(f"{name.strip()}: forbidden historical path")
        for label, data in history_blobs():
            findings.extend(inspect(data, label, values))
    if findings:
        raise SystemExit("\n".join(sorted(set(findings))))
    validate_artifacts()
    print("Caatinga and secret checks passed" + (" including reachable Git history." if args.history else "."))


if __name__ == "__main__":
    main()
