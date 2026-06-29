import pytest

from app.agent.persistence.serde import decode_typed_json, encode_typed_json


def test_typed_json_round_trip_for_plain_dict():
    type_name, payload = encode_typed_json({"a": 1, "b": ["x"]})

    assert type_name == "json"
    assert decode_typed_json(type_name, payload) == {"a": 1, "b": ["x"]}


def test_decode_typed_json_rejects_unsupported_payload_type():
    with pytest.raises(ValueError):
        decode_typed_json("pickle", "{}")


def test_encode_typed_json_rejects_unsupported_objects():
    with pytest.raises(TypeError):
        encode_typed_json({"x": object()})


def test_encode_typed_json_rejects_nan_values():
    with pytest.raises(ValueError):
        encode_typed_json({"x": float("nan")})
