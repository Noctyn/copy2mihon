"""Token extraction, path cleaning, text normalization, and path_word parsing utilities."""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
import re
from typing import Any, Dict, Optional, Tuple, Union
from urllib.parse import unquote, urlparse

logger = logging.getLogger(__name__)

# Codepoint mapping for Windows-1252 / Latin-1 mis-decoded UTF-8 sequences
CP1252_MAP = {
    0x20AC: 0x80,
    0x201A: 0x82,
    0x0192: 0x83,
    0x201E: 0x84,
    0x2026: 0x85,
    0x2020: 0x86,
    0x2021: 0x87,
    0x02C6: 0x88,
    0x2030: 0x89,
    0x0160: 0x8A,
    0x2039: 0x8B,
    0x0152: 0x8C,
    0x017D: 0x8E,
    0x2018: 0x91,
    0x2019: 0x92,
    0x201C: 0x93,
    0x201D: 0x94,
    0x2022: 0x95,
    0x2013: 0x96,
    0x2014: 0x97,
    0x02DC: 0x98,
    0x2122: 0x99,
    0x0161: 0x9A,
    0x203A: 0x9B,
    0x0153: 0x9C,
    0x017E: 0x9E,
    0x0178: 0x9F,
}

MOJIBAKE_MARKERS_SET = frozenset(
    {"ç", "¬", "å", "Ã", "Â", "é", "è", "æ", "§", "°", "¶", "·", "ä", "¸", "Š", "œ"}
)


def extract_token(token_or_auth: str) -> str:
    """Normalize token string from Cookie, 'Token <token>', 'Bearer <token>', quotes, or raw string."""
    raw = token_or_auth.strip().strip("\"'")
    if "=" in raw and (";" in raw or raw.lower().startswith(("token=", "authorization="))):
        match = re.search(
            r"(?:^|;\s*)(?:token|authorization)\s*=\s*([^;]+)",
            raw,
            re.IGNORECASE,
        )
        if match:
            raw = unquote(match.group(1)).strip().strip("\"'")
    if raw.lower().startswith("token "):
        raw = raw[6:].strip().strip("\"'")
    elif raw.lower().startswith("bearer "):
        raw = raw[7:].strip().strip("\"'")
    return raw


def clean_path(path_str: Union[str, Path]) -> str:
    """Strip surrounding whitespace and quotes from a filesystem path."""
    return str(path_str).strip().strip("\"'")


def normalize_path_word(raw: Optional[str]) -> str:
    """Normalize a CopyManga comic path_word or URL segment into a clean lowercase identifier."""
    if not raw:
        return ""
    clean = str(raw).strip().strip("/")
    if clean.startswith("http://") or clean.startswith("https://"):
        parsed = urlparse(clean)
        clean = parsed.path.strip("/")
    if clean.lower().startswith("comic/"):
        clean = clean[6:].strip("/")
    return clean.lower()


def stable_fallback_key(item: Dict[str, Any], comic_data: Optional[Dict[str, Any]] = None) -> str:
    """Generate a deterministic, process-independent fallback identifier when path_word/uuid is missing."""
    c_data = comic_data or (item.get("comic", item) if isinstance(item, dict) else {})
    if not isinstance(c_data, dict):
        c_data = {}
    seed = (
        c_data.get("name")
        or c_data.get("title")
        or (f"id_{c_data.get('id')}" if c_data.get("id") else None)
        or item.get("title")
        or (f"id_{item.get('id')}" if item.get("id") else None)
        or json.dumps(item, sort_keys=True, default=str)
    )
    digest = hashlib.sha1(str(seed).encode("utf-8", errors="ignore")).hexdigest()[:16]
    return f"nopathword_{digest}"


def extract_path_word(
    item: Dict[str, Any],
    comic_data: Optional[Dict[str, Any]] = None,
    fallback: bool = True,
) -> str:
    """Extract and normalize comic path_word from item dictionary, optionally falling back to deterministic key."""
    c_data = comic_data or (item.get("comic", item) if isinstance(item, dict) else {})
    if not isinstance(c_data, dict):
        c_data = {}

    raw_pw = (
        c_data.get("path_word")
        or c_data.get("uuid")
        or c_data.get("url")
        or item.get("url")
        or (f"id_{c_data.get('id')}" if c_data.get("id") else None)
        or ""
    )
    pw = normalize_path_word(raw_pw)
    if not pw and fallback:
        pw = stable_fallback_key(item, c_data)
        logger.warning(
            f"Could not find valid path_word for item, generated stable fallback identifier: {pw}"
        )
    return pw


def extract_chapter_ref(
    item: Dict[str, Any],
    comic_data: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[str], str]:
    """Extract the referenced chapter id and name across CopyManga payload variants."""
    c_data = comic_data or (item.get("comic", item) if isinstance(item, dict) else {})
    if not isinstance(c_data, dict):
        c_data = {}

    chapter = item.get("chapter") if isinstance(item.get("chapter"), dict) else {}
    last_chapter = c_data.get("last_chapter") if isinstance(c_data.get("last_chapter"), dict) else {}
    last_browse = item.get("last_browse") if isinstance(item.get("last_browse"), dict) else {}
    comic_browse = c_data.get("browse") if isinstance(c_data.get("browse"), dict) else {}

    raw_id = (
        item.get("last_chapter_id")
        or item.get("chapter_id")
        or item.get("chapter_uuid")
        or last_browse.get("last_browse_id")
        or last_browse.get("chapter_uuid")
        or last_browse.get("chapter_id")
        or comic_browse.get("chapter_uuid")
        or comic_browse.get("chapter_id")
        or chapter.get("uuid")
        or chapter.get("id")
        or last_chapter.get("uuid")
        or last_chapter.get("id")
    )
    raw_name = (
        item.get("last_chapter_name")
        or item.get("chapter_name")
        or last_browse.get("last_browse_name")
        or last_browse.get("chapter_name")
        or comic_browse.get("chapter_name")
        or chapter.get("name")
        or last_chapter.get("name")
        or ""
    )

    chapter_id = str(raw_id).strip() if raw_id else None
    chapter_name = repair_mojibake(str(raw_name)).strip() if raw_name else ""
    return chapter_id, chapter_name


def extract_explicit_read_time(item: Dict[str, Any]) -> Any:
    """Extract only explicit user reading timestamps (never comic.datetime_updated)."""
    if not isinstance(item, dict):
        return None
    return (
        item.get("datetime_modifier")
        or item.get("last_read_time")
        or item.get("browse_time")
        or item.get("datetime_updated")
    )


def extract_read_time(
    item: Dict[str, Any],
    comic_data: Optional[Dict[str, Any]] = None,
) -> Any:
    """Extract the last-read timestamp across CopyManga payload variants."""
    c_data = comic_data or (item.get("comic", item) if isinstance(item, dict) else {})
    if not isinstance(c_data, dict):
        c_data = {}

    return extract_explicit_read_time(item) or c_data.get("datetime_updated")


def repair_mojibake(text: Optional[str]) -> str:
    """Detect and repair UTF-8 text incorrectly decoded as Latin-1 or CP1252."""
    if not text:
        return ""

    if not (MOJIBAKE_MARKERS_SET & set(text)):
        return text

    for encoding in ("latin1", "cp1252"):
        try:
            return text.encode(encoding).decode("utf-8")
        except Exception:
            pass

    try:
        raw_bytes = bytearray()
        for char in text:
            code = ord(char)
            if code < 256:
                raw_bytes.append(code)
            elif code in CP1252_MAP:
                raw_bytes.append(CP1252_MAP[code])
            else:
                raise ValueError("Char outside 8-bit / CP1252 range")
        return raw_bytes.decode("utf-8")
    except Exception:
        pass

    replacements = {
        "ç¬¬": "第",
        "è©±": "話",
        "è¯": "话",
        "å ·": "卷",
        "å·»": "卷",
        "å®Œ": "完",
        "ä¸Š": "上",
        "ä¸‹": "下",
        "ä¸": "中",
        "è¯•çœ‹": "试看",
    }
    res = text
    for k, v in replacements.items():
        res = res.replace(k, v)
    return res
