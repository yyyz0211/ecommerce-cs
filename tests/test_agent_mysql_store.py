import pytest

from app.agent.persistence.serde import decode_namespace, encode_namespace


def test_namespace_round_trip_is_stable_json():
    encoded = encode_namespace(("users", "7", "preferences"))

    assert encoded == '["users","7","preferences"]'
    assert decode_namespace(encoded) == ("users", "7", "preferences")


def test_decode_namespace_rejects_non_array_json():
    with pytest.raises(ValueError):
        decode_namespace("{}")


def test_decode_namespace_rejects_non_string_items():
    with pytest.raises(ValueError):
        decode_namespace("[1]")
