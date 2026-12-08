import json
from decimal import Decimal, DecimalException
from time import monotonic
from typing import Any

import httpx


class RemoteFailure(Exception):
    def __init__(self, code: str, retryable: bool = False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj: dict[str, Any] = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def reject_constant(_: str) -> None:
    raise ValueError("non-finite JSON number")


def decode_json(raw: bytes) -> dict[str, Any]:
    value = json.loads(raw, parse_float=Decimal, parse_constant=reject_constant, object_pairs_hook=unique_object)
    if not isinstance(value, dict):
        raise json.JSONDecodeError("expected JSON object", "", 0)
    return value


def request_json(client: httpx.Client, method: str, url: str, *, max_bytes: int, **kwargs: Any) -> tuple[bytes, dict]:
    deadline = monotonic() + 6
    try:
        with client.stream(method, url, **kwargs) as response:
            if response.status_code != 200:
                transient = response.status_code in (408, 429, 500, 502, 503, 504)
                raise RemoteFailure("http_error", transient)
            content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json" and not content_type.endswith("+json"):
                raise RemoteFailure("content_type")
            data = bytearray()
            for chunk in response.iter_bytes(8192):
                if monotonic() > deadline:
                    raise RemoteFailure("timeout", True)
                if len(data) + len(chunk) > max_bytes:
                    raise RemoteFailure("response_too_large")
                data.extend(chunk)
    except httpx.TimeoutException as exc:
        raise RemoteFailure("timeout", True) from exc
    except (httpx.NetworkError, httpx.RemoteProtocolError) as exc:
        raise RemoteFailure("transport_error", True) from exc
    except httpx.HTTPError as exc:
        raise RemoteFailure("transport_error") from exc

    raw = bytes(data)
    try:
        return raw, decode_json(raw)
    except (ValueError, DecimalException, RecursionError) as exc:
        raise RemoteFailure("invalid_json") from exc
