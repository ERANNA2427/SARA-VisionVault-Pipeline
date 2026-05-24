from uploader import chunk_tags, normalize_privacy_status


def test_normalize_privacy_status_maps_draft_to_private():
    assert normalize_privacy_status("draft") == "private"


def test_normalize_privacy_status_accepts_public_values():
    assert normalize_privacy_status("public") == "public"
    assert normalize_privacy_status("unlisted") == "unlisted"


def test_chunk_tags_caps_to_max_chars():
    tags = ["a" * 250, "b" * 249, "c" * 50]
    selected = chunk_tags(tags, max_chars=500)
    assert len(selected) == 2
    assert sum(len(item) for item in selected) + 1 <= 500
