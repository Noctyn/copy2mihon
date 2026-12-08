"""Tests for parser module."""

from pathlib import Path

from copy2mihon.parser import (
    clean_path,
    extract_chapter_ref,
    extract_explicit_read_time,
    extract_path_word,
    extract_read_time,
    extract_token,
    normalize_path_word,
    repair_mojibake,
    stable_fallback_key,
)


def test_extract_token():
    assert extract_token("Token abc123xyz") == "abc123xyz"
    assert extract_token("bearer token_val") == "token_val"
    assert extract_token('"my_token"') == "my_token"
    assert extract_token("'my_token'") == "my_token"
    assert extract_token("raw_token") == "raw_token"
    assert extract_token("webp=1; token=cookie_tok_123; csrftoken=xyz") == "cookie_tok_123"
    assert extract_token("authorization=Token%20abc999") == "abc999"


def test_clean_path():
    assert clean_path('"D:/test/path.txt"') == "D:/test/path.txt"
    assert clean_path("  'C:/path'  ") == "C:/path"
    assert clean_path("normal_path") == "normal_path"
    path = Path("test/path.txt")
    assert clean_path(path) == str(path)


def test_normalize_path_word():
    assert normalize_path_word("onepiece") == "onepiece"
    assert normalize_path_word("/comic/onepiece/") == "onepiece"
    assert normalize_path_word("https://www.mangacopy.com/comic/naruto") == "naruto"
    assert normalize_path_word("BLEACH/") == "bleach"
    assert normalize_path_word("") == ""
    assert normalize_path_word(None) == ""


def test_extract_path_word():
    item1 = {"comic": {"path_word": "naruto"}}
    assert extract_path_word(item1) == "naruto"

    item2 = {"comic": {"uuid": "comic-uuid-123"}}
    assert extract_path_word(item2) == "comic-uuid-123"

    item3 = {"comic": {"id": 555}}
    assert extract_path_word(item3) == "id_555"

    item4 = {"comic": {"name": "Only Name Comic"}}
    pw4 = extract_path_word(item4)
    assert pw4.startswith("nopathword_")
    assert " " not in pw4

    item5 = {"other_field": "val"}
    pw5 = extract_path_word(item5, fallback=True)
    assert pw5.startswith("nopathword_")

    pw5_no_fallback = extract_path_word(item5, fallback=False)
    assert pw5_no_fallback == ""


def test_stable_fallback_key_determinism():
    """Verify that stable_fallback_key produces identical, deterministic output across calls and between bookshelf and history formats."""
    bookshelf_item = {
        "comic": {
            "name": "海贼王特别篇",
            "id": 999,
        }
    }
    history_item = {
        "comic": {
            "name": "海贼王特别篇",
            "id": 999,
        },
        "last_chapter_id": "ch1",
    }

    key1 = stable_fallback_key(bookshelf_item)
    key2 = stable_fallback_key(history_item)

    assert key1.startswith("nopathword_")
    assert key1 == key2  # Same title/id MUST map to identical fallback key


def test_extract_chapter_ref_variants():
    # CopyManga history style
    assert extract_chapter_ref(
        {"comic": {"path_word": "x"}, "last_chapter_id": 123, "last_chapter_name": "第3话"}
    ) == ("123", "第3话")

    # Alternate payload style used by other clients
    assert extract_chapter_ref(
        {"comic": {"path_word": "x"}, "chapter_id": "u-1", "chapter": {"name": "第4话"}}
    ) == ("u-1", "第4话")

    # Chapter info nested inside comic.last_chapter
    assert extract_chapter_ref(
        {"comic": {"path_word": "x", "last_chapter": {"uuid": "u-2", "name": "第5话"}}}
    ) == ("u-2", "第5话")

    assert extract_chapter_ref({"comic": {"path_word": "x"}}) == (None, "")

    # Shelf payload with last_browse / comic.browse (must not confuse with comic.last_chapter_id)
    assert extract_chapter_ref(
        {
            "last_browse": {"last_browse_id": "br-1", "last_browse_name": "第2话"},
            "comic": {"path_word": "x", "last_chapter_id": "latest-99", "last_chapter_name": "第99话"},
        }
    ) == ("br-1", "第2话")
    assert extract_chapter_ref(
        {
            "comic": {
                "path_word": "x",
                "last_chapter_id": "latest-99",
                "browse": {"chapter_uuid": "cb-2", "chapter_name": "第5话"},
            }
        }
    ) == ("cb-2", "第5话")


def test_extract_read_time_variants():
    assert extract_read_time({"datetime_modifier": "2026-08-01 10:00:00"}) == "2026-08-01 10:00:00"
    assert extract_read_time({"last_read_time": "2026-08-02 10:00:00"}) == "2026-08-02 10:00:00"
    assert extract_read_time({"browse_time": "2026-08-03 10:00:00"}) == "2026-08-03 10:00:00"
    assert extract_read_time(
        {"comic": {"datetime_updated": "2026-08-04 10:00:00"}}
    ) == "2026-08-04 10:00:00"
    assert extract_read_time({"comic": {"path_word": "x"}}) is None
    assert extract_explicit_read_time({"comic": {"datetime_updated": "2026-08-04 10:00:00"}}) is None
    assert extract_explicit_read_time({"datetime_modifier": "2026-08-01 10:00:00"}) == "2026-08-01 10:00:00"


def test_repair_mojibake():
    assert repair_mojibake("ç¬¬01å·»") == "第01巻"
    assert repair_mojibake("33è¯\x9då…¬å‘Š") == "33话公告"
    assert repair_mojibake("ç¬¬04è©±å‰\x8dç¯‡") == "第04話前篇"
    assert repair_mojibake("第01话") == "第01话"
