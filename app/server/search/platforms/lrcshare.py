#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LrcShare 搜索/封面/歌词适配。

API: https://api.lrcshare.com/v1
认证：X-API-Key + /catalog 签发的 X-LrcShare-Session。
API Key 可通过 LRCSHARE_API_KEY 环境变量覆盖。
"""

import os
import re
import threading
import time
from urllib.parse import quote

from .. import net
from ..lyric_tools import lrc_to_structured

BASE_URL = "https://api.lrcshare.com/v1"
# 与 Lyrico 官方插件使用同一公开客户端 Key；部署环境可用环境变量覆盖。
DEFAULT_API_KEY = "ls_b9160c7f8789e7b450e3c7c479b00da6"
SESSION_TTL = 24 * 60 * 60
CATALOG_TTL = 24 * 60 * 60
_WORD_TAG_RE = re.compile(r"<(\d{1,6})(?::(\d{1,6}))?>")

_cache_lock = threading.RLock()
_cached_session = ""
_cached_session_expiry = 0.0
_cached_catalog = None
_cached_catalog_expiry = 0.0


def _api_key():
    return (os.environ.get("LRCSHARE_API_KEY") or DEFAULT_API_KEY).strip()


def _request(path, params=None, timeout=None, session=True):
    """请求 LrcShare JSON API；catalog 不需要 session，其余接口自动复用会话。"""
    global _cached_session, _cached_session_expiry
    headers = {
        "Accept": "application/json",
        "X-API-Key": _api_key(),
    }
    if session and path != "/catalog":
        now = time.time()
        with _cache_lock:
            token = _cached_session if _cached_session_expiry > now else ""
        if not token:
            catalog = _request("/catalog", timeout=timeout, session=False)
            data = catalog.get("data") if isinstance(catalog, dict) else None
            token = str(data.get("session_token") or "") if isinstance(data, dict) else ""
            if token:
                with _cache_lock:
                    _cached_session = token
                    _cached_session_expiry = time.time() + SESSION_TTL
        if token:
            headers["X-LrcShare-Session"] = token

    return net.get_json(
        BASE_URL + path,
        params=params,
        headers=headers,
        timeout=timeout,
    )


def _response_data(response):
    if not isinstance(response, dict) or response.get("code") != 200:
        return None
    data = response.get("data")
    return data if isinstance(data, dict) else None


def _get_catalog(timeout=None):
    global _cached_catalog, _cached_catalog_expiry
    now = time.time()
    with _cache_lock:
        if _cached_catalog is not None and _cached_catalog_expiry > now:
            return _cached_catalog
    response = _request("/catalog", timeout=timeout)
    data = _response_data(response)
    if not data or not data.get("text"):
        return None
    with _cache_lock:
        _cached_catalog = data
        _cached_catalog_expiry = time.time() + CATALOG_TTL
    return data


def _catalog_allows(keyword="", title="", artist="", timeout=None):
    """目录快照仅做负向预过滤；快照不可用时放行，避免漏掉新数据。"""
    catalog = _get_catalog(timeout)
    if not catalog or not catalog.get("text"):
        return True
    text = str(catalog["text"]).lower()

    def any_hit(value):
        value = str(value or "").strip().lower()
        if not value:
            return False
        if value in text:
            return True
        return any(token in text for token in value.split() if token)

    if keyword:
        return any_hit(keyword)
    return any_hit(title) or any_hit(artist)


def _search_raw(keyword="", title="", artist="", page=1, page_size=20,
                timeout=None):
    params = {
        "type": "song",
        "limit": max(1, min(int(page_size or 20), 100)),
        "offset": (max(1, int(page or 1)) - 1) * max(1, int(page_size or 20)),
    }
    if title or artist:
        if title:
            params["title"] = title
        if artist:
            params["artist"] = artist
    elif keyword:
        params["keyword"] = keyword
    else:
        return []
    data = _response_data(_request("/search", params=params, timeout=timeout))
    items = data.get("items") if data else None
    return items if isinstance(items, list) else []


def _join_names(items, separator="/"):
    if not isinstance(items, list):
        return ""
    return separator.join(
        str(item.get("name") or "").strip()
        for item in items
        if isinstance(item, dict) and item.get("name")
    )


def _map_song(item, separator="/"):
    album = item.get("album") if isinstance(item.get("album"), dict) else {}
    artists = _join_names(item.get("artists"), separator)
    album_artist = _join_names(album.get("artists"), separator)
    album_year = album.get("year")
    song_id = str(item.get("id") or "")
    fields = {
        "title": str(item.get("title") or ""),
        "artist": artists,
        "album": str(album.get("name") or ""),
        "date": str(album_year) if album_year else "",
        "cover_url": str(album.get("cover") or ""),
    }
    if album_artist:
        fields["album_artist"] = album_artist
    genres = item.get("genres")
    if isinstance(genres, list) and genres:
        fields["genre"] = separator.join(str(x) for x in genres if x)
    return {
        "id": song_id,
        "title": fields["title"],
        "artist": artists,
        "album": fields["album"],
        "duration": int(item.get("duration") or 0),
        "date": fields["date"],
        "trackNumber": "",
        "discNumber": "",
        "picUrl": fields["cover_url"],
        "fields": fields,
        "internal": {"lrcshare_id": song_id},
    }


def _detail(song, timeout=None, lyric_lines=False):
    song_id = str((song.get("internal") or {}).get("lrcshare_id") or song.get("id") or "")
    if not song_id:
        return None
    params = {"lyric_lines": "1"} if lyric_lines else {}
    return _response_data(_request(
        "/song/" + quote(song_id, safe=""),
        params=params,
        timeout=timeout,
    ))


def _enrich_song(song, timeout=None, separator="/"):
    detail = _detail(song, timeout=timeout, lyric_lines=True)
    if not detail:
        return
    fields = song.setdefault("fields", {})
    album = detail.get("album") if isinstance(detail.get("album"), dict) else {}
    if not fields.get("album_artist"):
        album_artist = _join_names(album.get("artists"), separator)
        if album_artist:
            fields["album_artist"] = album_artist
    for key in ("lyricist", "composer"):
        value = detail.get(key)
        if not fields.get(key) and isinstance(value, list) and value:
            fields[key] = separator.join(str(x) for x in value if x)
    if not fields.get("comment") and detail.get("comment"):
        fields["comment"] = str(detail["comment"])
    if detail.get("track"):
        song["trackNumber"] = str(detail["track"])
        fields["track_number"] = str(detail["track"])
    if detail.get("disc"):
        fields["disc_number"] = str(detail["disc"])
    if detail.get("lrc"):
        fields["lyrics"] = str(detail["lrc"])
    lyric_lines = detail.get("lyric_lines")
    if isinstance(lyric_lines, dict) and lyric_lines.get("versions"):
        song.setdefault("internal", {})["lyric_lines"] = lyric_lines


def search_songs(keyword, page=1, page_size=20, timeout=None,
                 title="", artist="", separator="/", enrich=True):
    """搜索歌曲，支持 keyword 模糊搜索和 title/artist 结构化搜索。"""
    keyword = str(keyword or "").strip()
    title = str(title or "").strip()
    artist = str(artist or "").strip()
    if not keyword and not title and not artist:
        return []
    if not _catalog_allows(keyword, title, artist, timeout):
        return []
    items = _search_raw(
        keyword=keyword, title=title, artist=artist,
        page=page, page_size=page_size, timeout=timeout,
    )
    songs = [
        _map_song(item, separator)
        for item in items
        if isinstance(item, dict) and item.get("id") and item.get("title")
    ]
    if enrich:
        for song in songs:
            try:
                _enrich_song(song, timeout=timeout, separator=separator)
            except Exception:
                # 详情补全失败不影响搜索结果。
                continue
    return songs


def search_covers(keyword, search_type=0, page=1, page_size=5, timeout=None):
    """LrcShare 仅提供歌曲封面，search_type 沿用统一接口参数。"""
    return [
        song for song in search_songs(
            keyword, page=page, page_size=page_size,
            timeout=timeout, enrich=False,
        )
        if song.get("picUrl")
    ]


def _strip_word_tags(text):
    return _WORD_TAG_RE.sub("", str(text or ""))


def _words_to_line(text, line_start, line_end):
    """把 LrcShare 的 <偏移[:时长]> 标签转换为结构化词时间。"""
    matches = list(_WORD_TAG_RE.finditer(str(text or "")))
    if not matches:
        return str(text or "")
    words = []
    for index, match in enumerate(matches):
        start = line_start + int(match.group(1))
        next_start = (
            line_start + int(matches[index + 1].group(1))
            if index + 1 < len(matches) else line_end
        )
        duration = int(match.group(2) or 0)
        end = start + duration if duration > 0 else next_start
        body_start = match.end()
        body_end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = str(text)[body_start:body_end]
        if body:
            words.append([start, max(start, end), body])
    return words if words else _strip_word_tags(text)


def _version_lines(rows, word_level=False):
    timed = [
        row for row in (rows or [])
        if isinstance(row, dict) and row.get("time_ms") is not None
    ]
    timed.sort(key=lambda row: int(row.get("time_ms") or 0))
    lines = []
    index = 0
    while index < len(timed):
        row = timed[index]
        start = int(row.get("time_ms") or 0)
        same_time = []
        explicit_end = None
        while index < len(timed) and int(timed[index].get("time_ms") or 0) == start:
            current = timed[index]
            text = str(current.get("text") or "")
            if text and text not in same_time:
                same_time.append(text)
            end_ms = current.get("end_ms")
            if end_ms is not None and int(end_ms) > start:
                explicit_end = int(end_ms)
            index += 1
        if not same_time:
            continue
        next_start = int(timed[index].get("time_ms") or 0) if index < len(timed) else start + 3000
        end = explicit_end or next_start
        if word_level and len(same_time) == 1 and _WORD_TAG_RE.search(same_time[0]):
            body = _words_to_line(same_time[0], start, end)
        else:
            body = "\n".join(_strip_word_tags(text) for text in same_time)
        if body:
            lines.append([start, end, body])
    return lines


def _structured_from_versions(lyric_lines, song):
    versions = lyric_lines.get("versions") or []
    original_version = next(
        (version for version in versions
         if isinstance(version, dict) and version.get("kind") == "original"),
        None,
    )
    if not original_version:
        return None
    original = _version_lines(original_version.get("rows"), word_level=True)
    if not original:
        return None
    translated_rows = []
    romanization_rows = []
    credits = []
    for version in versions:
        if not isinstance(version, dict):
            continue
        kind = version.get("kind")
        if kind == "translation":
            translated_rows.extend(version.get("rows") or [])
        elif kind == "romanization":
            romanization_rows.extend(version.get("rows") or [])
        comment = version.get("comment")
        if comment and comment not in credits:
            credits.append(str(comment))
    fields = song.get("fields") or {}
    if credits:
        fields["comment"] = "\n".join(credits)
    result = {
        "original": original,
        "translated": _version_lines(translated_rows) if translated_rows else [],
        "romanization": _version_lines(romanization_rows, word_level=True)
                        if romanization_rows else [],
    }
    return result


def get_lyrics(song, timeout=None):
    """优先返回多语言/逐字结构化歌词，回退到原始 LRC。"""
    detail = None
    internal = song.get("internal") if isinstance(song.get("internal"), dict) else {}
    lyric_lines = internal.get("lyric_lines")
    if not isinstance(lyric_lines, dict):
        detail = _detail(song, timeout=timeout, lyric_lines=True)
        lyric_lines = detail.get("lyric_lines") if detail else None
    if isinstance(lyric_lines, dict) and lyric_lines.get("versions"):
        structured = _structured_from_versions(lyric_lines, song)
        if structured and structured.get("original"):
            return structured

    fields = song.get("fields") if isinstance(song.get("fields"), dict) else {}
    lrc_text = fields.get("lyrics")
    if not lrc_text:
        if detail is None:
            detail = _detail(song, timeout=timeout)
        lrc_text = detail.get("lrc") if detail else ""
    original = lrc_to_structured(lrc_text or "")
    return {
        "original": original,
        "translated": [],
        "romanization": [],
    }


if __name__ == "__main__":
    pass
