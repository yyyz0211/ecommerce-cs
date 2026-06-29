"""JSON-safe persistence serialization helpers."""

from __future__ import annotations

import json
from typing import Any


def encode_typed_json(value: Any) -> tuple[str, str]:
    return "json", json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def decode_typed_json(type_name: str, payload: str) -> Any:
    if type_name != "json":
        raise ValueError(f"Unsupported payload type: {type_name}")
    return json.loads(payload)


def encode_namespace(namespace: tuple[str, ...]) -> str:
    return json.dumps(list(namespace), ensure_ascii=False, separators=(",", ":"))


def decode_namespace(value: str) -> tuple[str, ...]:
    decoded = json.loads(value)
    if not isinstance(decoded, list) or not all(isinstance(item, str) for item in decoded):
        raise ValueError("namespace must be a JSON array of strings")
    return tuple(decoded)
