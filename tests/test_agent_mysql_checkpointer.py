from app.agent.persistence.serde import decode_typed_json, encode_typed_json


def test_typed_json_round_trip_for_plain_dict():
    type_name, payload = encode_typed_json({"a": 1, "b": ["x"]})

    assert type_name == "json"
    assert decode_typed_json(type_name, payload) == {"a": 1, "b": ["x"]}
