"""Tests for serializer module."""

import json
from copy2mihon.models import (
    MihonBackup,
    MihonCategory,
    MihonChapter,
    MihonHistory,
    MihonManga,
    MihonSource,
)
from copy2mihon.proto.serializer import (
    build_protobuf_backup,
    export_to_json,
    export_to_tachibk,
    read_tachibk,
)


def test_build_protobuf_and_serialize(tmp_path):
    backup = MihonBackup(
        backup_sources=[MihonSource(source_id=12345, name="Test Source")],
        backup_categories=[MihonCategory(name="Test Category", id=1, order=0)],
        backup_manga=[
            MihonManga(
                source=12345,
                url="/comic/test",
                title="Test Manga",
                categories=[0],
                chapters=[
                    MihonChapter(
                        url="/comic/test/chapter/ch1",
                        name="Ch 1",
                        read=True,
                        chapter_number=1.0,
                    )
                ],
                history=[
                    MihonHistory(
                        url="/comic/test/chapter/ch1",
                        last_read=1700000000000,
                    )
                ],
            )
        ],
    )

    pb = build_protobuf_backup(backup)
    assert len(pb.backupManga) == 1
    assert pb.backupManga[0].title == "Test Manga"
    assert pb.backupManga[0].chapters[0].name == "Ch 1"

    tachibk_path = tmp_path / "test.tachibk"
    export_to_tachibk(backup, tachibk_path)
    assert tachibk_path.exists()

    loaded_pb = read_tachibk(tachibk_path)
    assert len(loaded_pb.backupManga) == 1
    assert loaded_pb.backupManga[0].title == "Test Manga"


def test_export_to_json(tmp_path):
    backup = MihonBackup(
        backup_sources=[MihonSource(source_id=12345, name="Test Source")],
        backup_categories=[MihonCategory(name="Test Category", id=1, order=0)],
        backup_manga=[
            MihonManga(
                source=12345,
                url="/comic/test",
                title="Test Manga",
                thumbnail_url="https://example.com/cover.jpg",
                categories=[0],
                chapters=[
                    MihonChapter(
                        url="/comic/test/chapter/ch1",
                        name="Ch 1",
                        last_page_read=1,
                    )
                ],
                history=[
                    MihonHistory(
                        url="/comic/test/chapter/ch1",
                        last_read=1700000000000,
                    )
                ],
            )
        ],
    )

    json_path = tmp_path / "test.json"
    export_to_json(backup, json_path)
    assert json_path.exists()

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert "backupManga" in data
    assert len(data["backupManga"]) == 1
    manga = data["backupManga"][0]
    assert manga["title"] == "Test Manga"
    # Nested fields must use camelCase keys matching the Mihon backup schema
    assert "thumbnailUrl" in manga
    assert "thumbnail_url" not in manga
    assert "dateAdded" in manga
    assert "date_added" not in manga
    assert "chapterFlags" in manga
    assert manga["chapters"][0]["lastPageRead"] == 1
    assert "last_page_read" not in manga["chapters"][0]
    assert "dateFetch" in manga["chapters"][0]
    assert manga["history"][0]["lastRead"] == 1700000000000
    assert "readDuration" in manga["history"][0]
    assert data["backupSources"][0]["sourceId"] == 12345
    assert "source_id" not in data["backupSources"][0]


def test_komikku_sync_fields_survive_tachibk_roundtrip(tmp_path):
    """Komikku still writes manga/chapter lastModifiedAt+version; keep them intact."""
    import gzip

    from copy2mihon.proto import schema_mihon_pb2

    backup = schema_mihon_pb2.Backup()
    m = backup.backupManga.add()
    m.source = 1
    m.url = "/comic/sync_comic"
    m.lastModifiedAt = 111
    m.version = 7
    ch = m.chapters.add()
    ch.url = "/comic/sync_comic/chapter/a"
    ch.name = "第1话"
    ch.lastModifiedAt = 222
    ch.version = 3

    path = tmp_path / "sync.tachibk"
    with gzip.open(path, "wb") as f:
        f.write(backup.SerializeToString())

    loaded = read_tachibk(path)
    lm = loaded.backupManga[0]
    assert lm.lastModifiedAt == 111
    assert lm.version == 7
    assert lm.chapters[0].lastModifiedAt == 222
    assert lm.chapters[0].version == 3


def test_komikku_extended_passthrough_fields_survive_roundtrip(tmp_path):
    import gzip
    from copy2mihon.proto import schema_mihon_pb2

    backup = schema_mihon_pb2.Backup()
    backup.backupSavedSearches.append(b"saved-search-1")
    backup.backupFeeds.append(b"feed-1")
    m = backup.backupManga.add()
    m.source = 1
    m.url = "/comic/komikku_ext"
    m.mergedMangaReferences.append(b"merged-ref")
    m.flatMetadata = b"flat-meta"
    m.customStatus = 2
    m.customThumbnailUrl = "https://example.com/custom.jpg"
    m.customTitle = "Custom Title"
    m.customArtist = "Custom Artist"
    m.customAuthor = "Custom Author"
    m.customDescription = "Custom Desc"
    m.customGenre.append("Action")

    path = tmp_path / "komikku_ext.tachibk"
    with gzip.open(path, "wb") as f:
        f.write(backup.SerializeToString())

    loaded = read_tachibk(path)
    assert list(loaded.backupSavedSearches) == [b"saved-search-1"]
    assert list(loaded.backupFeeds) == [b"feed-1"]
    lm = loaded.backupManga[0]
    assert list(lm.mergedMangaReferences) == [b"merged-ref"]
    assert bytes(lm.flatMetadata) == b"flat-meta"
    assert lm.customStatus == 2
    assert lm.customThumbnailUrl == "https://example.com/custom.jpg"
    assert lm.customTitle == "Custom Title"
    assert lm.customArtist == "Custom Artist"
    assert lm.customAuthor == "Custom Author"
    assert lm.customDescription == "Custom Desc"
    assert list(lm.customGenre) == ["Action"]
