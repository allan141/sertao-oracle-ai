from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import Annotated

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)
from stellar_sdk import StrKey

from .domain import Problem
from .transport import decode_json

WasmHash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
MAX_ARTIFACT_BYTES = 256 * 1024


def validate_contract_strkey(value: str) -> str:
    if not StrKey.is_valid_contract(value):
        raise ValueError("invalid Stellar contract StrKey")
    return value


def published_program_contract() -> str:
    path = Path(__file__).resolve().parents[2] / "deployments" / "testnet-climate-v1.json"
    try:
        deployment = decode_json(path.read_bytes())
        if deployment.get("network") != "testnet" or deployment.get("contractName") != "climate":
            raise ValueError("unexpected program deployment")
        contract_id = deployment["contractId"]
        if not isinstance(contract_id, str):
            raise TypeError("invalid program contract ID")
        return validate_contract_strkey(contract_id)
    except (OSError, KeyError, ValueError, TypeError, ArithmeticError, RecursionError) as exc:
        raise Problem("program_contract_unavailable") from exc


ContractId = Annotated[str, AfterValidator(validate_contract_strkey)]


class HistoricalDeployment(BaseModel):
    model_config = ConfigDict(frozen=True)

    contractId: ContractId
    wasmHash: WasmHash
    deployedAt: AwareDatetime
    supersededAt: AwareDatetime
    reason: str | None = None
    upgradeType: str | None = None

    @model_validator(mode="after")
    def chronological(self):
        if self.supersededAt < self.deployedAt:
            raise ValueError("superseded before deployment")
        return self


class ContractArtifact(BaseModel):
    model_config = ConfigDict(frozen=True)

    contractId: ContractId
    wasmHash: WasmHash
    deployedAt: AwareDatetime
    sourcePath: str = Field(min_length=1)
    wasmPath: str = Field(min_length=1)
    resolvedDeployArgs: dict[str, str | bool | int | float] = Field(default_factory=dict)
    history: tuple[HistoricalDeployment, ...] = ()

class ArtifactNetwork(BaseModel):
    contracts: dict[str, ContractArtifact]


class Artifact(BaseModel):
    project: str = Field(min_length=1)
    version: int = Field(strict=True, ge=1, le=2)
    networks: dict[str, ArtifactNetwork]


class Deployment(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_id: str
    wasm_hash: WasmHash
    deployed_at: AwareDatetime
    schema_version: int
    revision: str
    history: tuple[HistoricalDeployment, ...]
    recorded_admin: str | None = Field(default=None, exclude=True)
    recorded_climate: str | None = Field(default=None, exclude=True)
    recorded_benefits: str | None = Field(default=None, exclude=True)

    def upgraded_from(self, wasm_hash: str) -> bool:
        if not self.history:
            return False
        previous = self.history[-1]
        return (previous.upgradeType == "in-place" and previous.contractId == self.contract_id
                and previous.wasmHash == wasm_hash and wasm_hash != self.wasm_hash
                and previous.deployedAt < self.deployed_at)


def account_field(value: object) -> str | None:
    return value if isinstance(value, str) and StrKey.is_valid_ed25519_public_key(value) else None


class ArtifactResolver:
    def __init__(self, path: Path):
        self.path = path
        self._lock = Lock()
        self._valid: Deployment | None = None

    @property
    def last_good_revision(self) -> str | None:
        with self._lock:
            return self._valid.revision if self._valid else None

    def resolve(self) -> Deployment:
        with self._lock:
            try:
                with self.path.open("rb") as file:
                    raw = file.read(MAX_ARTIFACT_BYTES + 1)
            except FileNotFoundError as exc:
                raise Problem("artifact_missing") from exc
            except OSError as exc:
                raise Problem("artifact_unreadable") from exc
            if len(raw) > MAX_ARTIFACT_BYTES:
                raise Problem("artifact_too_large")
            revision = sha256(raw).hexdigest()
            if self._valid and self._valid.revision == revision:
                return self._valid
            try:
                document = decode_json(raw)
                if isinstance(document.get("networks"), dict) and set(document["networks"]) != {"testnet"}:
                    raise Problem("artifact_network_mismatch")
                artifact = Artifact.model_validate(document)
            except (ValueError, ArithmeticError, RecursionError) as exc:
                raise Problem("artifact_invalid") from exc
            contract = artifact.networks["testnet"].contracts.get("climate")
            if contract is None:
                raise Problem("artifact_contract_missing")
            admin = contract.resolvedDeployArgs.get("admin")
            encoded_roles = contract.resolvedDeployArgs.get("operators")
            try:
                roles = decode_json(encoded_roles.encode()) if isinstance(encoded_roles, str) else {}
            except (ValueError, ArithmeticError, RecursionError) as exc:
                raise Problem("artifact_invalid_operators") from exc
            self._valid = Deployment(contract_id=contract.contractId, wasm_hash=contract.wasmHash,
                                     deployed_at=contract.deployedAt, schema_version=artifact.version,
                                     revision=revision, history=contract.history,
                                     recorded_admin=account_field(admin),
                                     recorded_climate=account_field(roles.get("climate")),
                                     recorded_benefits=account_field(roles.get("benefits")))
            return self._valid
