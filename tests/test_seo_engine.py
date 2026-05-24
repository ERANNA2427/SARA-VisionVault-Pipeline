from seo_engine import parse_metadata_payload


def test_parse_metadata_payload_with_plain_json():
    content = '{"title":"T","description":"D","tags":["a","b"]}'
    payload = parse_metadata_payload(content)
    assert payload["title"] == "T"
    assert payload["description"] == "D"
    assert payload["tags"] == ["a", "b"]


def test_parse_metadata_payload_with_fenced_json():
    content = """```json
    {"title":"T2","description":"D2","tags":"x,y"}
    ```"""
    payload = parse_metadata_payload(content)
    assert payload["title"] == "T2"
    assert payload["description"] == "D2"
    assert payload["tags"] == "x,y"
