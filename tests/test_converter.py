"""Tests for converter module."""

from datetime import datetime, timezone

import pytest
from copy2mihon.converter import (
    convert_copymanga_all_to_backup,
    comic_dict_to_mihon_manga,
    create_chapter_and_history,
    normalize_manga_url,
    normalize_status,
    parse_category_names,
    parse_chapter_number,
    parse_datetime_to_ms,
)
from copy2mihon.models import DEFAULT_COPYMANGA_SOURCE_ID


def test_parse_category_names():
    assert parse_category_names("拷贝漫画") == ["拷贝漫画"]
    assert parse_category_names("分类1, 分类2 , 分类3") == ["分类1", "分类2", "分类3"]
    assert parse_category_names("none") == []
    assert parse_category_names("") == []
    assert parse_category_names(None) == []


def test_normalize_manga_url():
    assert normalize_manga_url("onepiece") == "/comic/onepiece"
    assert normalize_manga_url("/comic/onepiece") == "/comic/onepiece"
    assert normalize_manga_url("https://www.mangacopy.com/comic/onepiece") == "/comic/onepiece"
    assert normalize_manga_url("") == ""


def test_normalize_status():
    assert normalize_status(0) == 1
    assert normalize_status(1) == 2
    assert normalize_status("连载中") == 1
    assert normalize_status("已完结") == 2
    # CopyManga returns {"value": ..., "display": ...}
    assert normalize_status({"value": 0, "display": "连载中"}) == 1
    assert normalize_status({"value": 1, "display": "已完结"}) == 2
    # display-only payloads must not be treated as completed
    assert normalize_status({"display": "連載中"}) == 1
    assert normalize_status({"unexpected": "shape"}) == 1
    # English words should not match on substrings like "pending"
    assert normalize_status("pending") == 1
    assert normalize_status("completed") == 2


def test_parse_datetime_naive_is_beijing_time():
    expected = int(datetime(2026, 8, 25, 2, 0, tzinfo=timezone.utc).timestamp() * 1000)
    assert parse_datetime_to_ms("2026-08-25 10:00:00") == expected
    assert parse_datetime_to_ms("2026-08-25T10:00:00") == expected
    # Explicit offsets are respected
    assert parse_datetime_to_ms("2026-08-25T10:00:00+08:00") == expected
    assert parse_datetime_to_ms("2026-08-25T02:00:00Z") == expected


def test_create_chapter_and_history():
    ch, hist = create_chapter_and_history(
        path_word="naruto",
        chapter_id="uuid-ch-1",
        chapter_name="第01话",
        read_time_ms=1700000000000,
    )
    assert ch is not None
    assert ch.url == "/comic/naruto/chapter/uuid-ch-1"
    assert ch.name == "第01话"
    assert ch.chapter_number == 1.0
    assert ch.read is True
    assert hist is not None
    assert hist.url == "/comic/naruto/chapter/uuid-ch-1"
    assert hist.last_read == 1700000000000


def test_parse_chapter_number_prefers_explicit_marker():
    assert parse_chapter_number("第2卷 第10话") == 10.0
    assert parse_chapter_number("第01-04话") == 4.0
    assert parse_chapter_number("2018-02-15 ヤングジャンプ 2018 No.11") == 11.0
    assert parse_chapter_number("阅读历史") == 0.0


def test_comic_dict_to_mihon_manga_raw_comic():
    raw_item = {
        "comic": {
            "name": "海贼王",
            "path_word": "onepiece",
            "author": [{"name": "尾田荣一郎"}],
            "brief": "大海贼时代",
            "cover": "https://example.com/cover.jpg",
            "status": 0,
            "theme": [{"name": "热血"}, {"name": "冒险"}],
        }
    }
    manga = comic_dict_to_mihon_manga(raw_item, category_ids=[0])
    assert manga.title == "海贼王"
    assert manga.url == "/comic/onepiece"
    assert manga.author == "尾田荣一郎"
    assert "热血" in manga.genre
    assert manga.categories == [0]
    assert manga.source == DEFAULT_COPYMANGA_SOURCE_ID


def test_url_collision_fallback_when_path_word_missing():
    """Verify that multiple items without path_word do not overwrite each other."""
    item1 = {"comic": {"name": "Dirty Comic 1", "id": 1001}}
    item2 = {"comic": {"name": "Dirty Comic 2", "id": 1002}}

    backup = convert_copymanga_all_to_backup(
        collected_items=[item1, item2],
        browse_history_items=None,
    )
    assert len(backup.backup_manga) == 2
    assert backup.backup_manga[0].url != backup.backup_manga[1].url
    assert backup.backup_manga[0].title == "Dirty Comic 1"
    assert backup.backup_manga[1].title == "Dirty Comic 2"


def test_convert_copymanga_all_to_backup_matches_bookshelf_and_history_without_path_word():
    """Verify that bookshelf and history items for the same comic without path_word merge into 1 entry."""
    book_item = {"comic": {"name": "No Path Comic", "id": 8888}}
    hist_item = {
        "comic": {"name": "No Path Comic", "id": 8888},
        "last_chapter_id": "uuid-99",
        "last_chapter_name": "第99话",
    }

    backup = convert_copymanga_all_to_backup(
        collected_items=[book_item],
        browse_history_items=[hist_item],
    )
    assert len(backup.backup_manga) == 1
    assert backup.backup_manga[0].favorite is True
    assert len(backup.backup_manga[0].chapters) == 1
    assert backup.backup_manga[0].chapters[0].name == "第99话"


def test_history_only_manga_uses_actual_read_time_not_date_added():
    """New manga from history must store the read timestamp, not fall back to now."""
    hist_item = {
        "comic": {"path_word": "comic-c", "name": "Comic C"},
        "chapter_id": "uuid-c9",
        "chapter": {"name": "第9话"},
        "last_read_time": "2026-08-21 12:00:00",
    }

    backup = convert_copymanga_all_to_backup(
        collected_items=[],
        browse_history_items=[hist_item],
    )

    assert len(backup.backup_manga) == 1
    manga = backup.backup_manga[0]
    assert manga.chapters[0].read is True
    expected_ms = int(datetime(2026, 8, 21, 4, 0, tzinfo=timezone.utc).timestamp() * 1000)
    assert manga.history[0].last_read == expected_ms


def test_convert_copymanga_all_to_backup_with_custom_multiple_categories():
    collected = [
        {"comic": {"name": "Manga 1", "path_word": "m1"}},
    ]
    backup = convert_copymanga_all_to_backup(
        collected_items=collected,
        browse_history_items=None,
        category_name="分类A, 分类B",
    )
    assert len(backup.backup_categories) == 2
    assert backup.backup_categories[0].name == "分类A"
    assert backup.backup_categories[0].order == 0
    assert backup.backup_categories[1].name == "分类B"
    assert backup.backup_categories[1].order == 1
    assert backup.backup_manga[0].categories == [0, 1]


def test_convert_copymanga_all_to_backup_without_category():
    collected = [
        {"comic": {"name": "Manga 1", "path_word": "m1"}},
    ]
    backup = convert_copymanga_all_to_backup(
        collected_items=collected,
        browse_history_items=None,
        category_name="none",
    )
    assert len(backup.backup_categories) == 0
    assert backup.backup_manga[0].categories == []


def test_comic_status_zero_not_overridden_and_last_browse_extracted():
    raw_item = {
        "status": 1,  # outer item status must not override comic.status == 0
        "last_browse": {"last_browse_id": "br-uuid-7", "last_browse_name": "第7话"},
        "comic": {
            "name": "Ongoing With Browse",
            "path_word": "ongoing_browse",
            "status": 0,
            "datetime_updated": "2026-11-21",
        },
    }
    manga = comic_dict_to_mihon_manga(raw_item)
    assert manga.status == 1
    assert len(manga.chapters) == 1
    assert manga.chapters[0].url == "/comic/ongoing_browse/chapter/br-uuid-7"
    assert len(manga.history) == 1
