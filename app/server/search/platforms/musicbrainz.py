#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MusicBrainz 搜索与封面适配。

数据源：MusicBrainz Web Service 2；封面由 Cover Art Archive 提供。
MusicBrainz 没有歌词接口，因此本平台仅提供歌曲搜索和封面搜索。
"""

import threading
import time

from .. import net

BASE_URL = "https://musicbrainz.org/ws/2"
COVER_URL = "https://coverartarchive.org/release/"
USER_AGENT = (
    "FnMusicEnhance-MusicBrainz/1.0 "
    "(https://github.com/kuilei0926/FnMusicEnhance)"
)
CACHE_TTL = 7 * 24 * 60 * 60
MIN_REQUEST_INTERVAL = 1.05
REQUEST_RETRIES = 3
RETRY_INTERVAL = 2.1

_request_lock = threading.RLock()
_last_request_at = 0.0
_detail_cache = {}
_detail_cache_lock = threading.RLock()


def _escape_query(value):
    return str(value or "").replace("\\", "\\\\").replace('"', '\\"')


def _build_structured_query(title="", artist=""):
    """根据结构化歌名/歌手字段构建 Lucene 查询。"""
    title = _escape_query(title)
    artist = _escape_query(artist)
    if title and artist:
        return '(recording:"%s" AND artist:"%s")^4' % (title, artist)
    if title:
        return 'recording:"%s"' % title
    if artist:
        return 'artist:"%s"' % artist
    return ""


def _build_query(keyword):
    """优先匹配 recording + artist，保留整体短语兜底。"""
    keyword = str(keyword or "").strip()
    tokens = keyword.split()
    if len(tokens) < 2:
        return keyword
    clauses = []
    for index in range(1, min(len(tokens), 7)):
        title = _escape_query(" ".join(tokens[:index]))
        artist = _escape_query(" ".join(tokens[index:]))
        clauses.append('(recording:"%s" AND artist:"%s")^4' % (title, artist))
    clauses.append('"%s"' % _escape_query(keyword))
    return " OR ".join(clauses)


def _request(path, params=None, timeout=None, cache_key=None):
    """MusicBrainz 要求可识别 User-Agent，且公共服务限流约为 1 次/秒。"""
    global _last_request_at
    if cache_key:
        now = time.time()
        with _detail_cache_lock:
            cached = _detail_cache.get(cache_key)
            if cached and cached[0] > now:
                return cached[1]

    result = None
    for attempt in range(REQUEST_RETRIES):
        with _request_lock:
            wait = MIN_REQUEST_INTERVAL - (time.monotonic() - _last_request_at)
            if wait > 0:
                time.sleep(wait)
            try:
                result = net.get_json(
                    BASE_URL + path,
                    params=dict(params or {}, fmt="json"),
                    headers={
                        "Accept": "application/json",
                        "User-Agent": USER_AGENT,
                    },
                    timeout=timeout or 20,
                )
            finally:
                _last_request_at = time.monotonic()
        if isinstance(result, dict):
            break
        if attempt + 1 < REQUEST_RETRIES:
            # MusicBrainz 公共服务偶发 503/限流；间隔后有限重试。
            time.sleep(RETRY_INTERVAL)

    if cache_key and isinstance(result, dict):
        with _detail_cache_lock:
            _detail_cache[cache_key] = (time.time() + CACHE_TTL, result)
    return result


def _join_artist_credit(credit, separator="/"):
    if not isinstance(credit, list):
        return ""
    result = ""
    for index, part in enumerate(credit):
        if not isinstance(part, dict) or not part.get("name"):
            continue
        result += str(part["name"])
        if part.get("joinphrase"):
            result += str(part["joinphrase"])
        elif index < len(credit) - 1:
            result += separator
    return result.strip()


def _extract_genres(detail):
    genres = detail.get("genres") or []
    mapped = [
        (str(item.get("name")), int(item.get("count") or 0))
        for item in genres if isinstance(item, dict) and item.get("name")
    ]
    mapped.sort(key=lambda item: item[1], reverse=True)
    return [item[0] for item in mapped]


def _extract_work_mbid(detail):
    for relation in detail.get("relations") or []:
        if (isinstance(relation, dict)
                and relation.get("target-type") == "work"
                and isinstance(relation.get("work"), dict)
                and relation["work"].get("id")):
            return str(relation["work"]["id"])
    return ""


def _extract_credits(work):
    composers, lyricists = [], []
    for relation in work.get("relations") or []:
        if not isinstance(relation, dict):
            continue
        artist = relation.get("artist") or {}
        name = artist.get("name")
        if not name:
            continue
        if relation.get("type") in ("composer", "writer"):
            composers.append(str(name))
        if relation.get("type") in ("lyricist", "writer"):
            lyricists.append(str(name))
    return composers, lyricists


def _map_recording(recording, separator="/"):
    releases = recording.get("releases") or []
    release = releases[0] if releases and isinstance(releases[0], dict) else {}
    media = release.get("media") or []
    medium = media[0] if media and isinstance(media[0], dict) else {}
    tracks = medium.get("tracks") or medium.get("track") or []
    track = tracks[0] if tracks and isinstance(tracks[0], dict) else {}

    artist = _join_artist_credit(recording.get("artist-credit"), separator)
    album_artist = _join_artist_credit(release.get("artist-credit"), separator)
    date = str(release.get("date") or recording.get("first-release-date") or "")
    title = str(recording.get("title") or "")
    album = str(release.get("title") or "")
    release_id = str(release.get("id") or "")
    cover = COVER_URL + release_id + "/front" if release_id else ""

    fields = {
        "title": title,
        "artist": artist,
        "album": album,
        "date": date,
    }
    if album_artist:
        fields["album_artist"] = album_artist
    if track.get("number"):
        fields["track_number"] = str(track["number"])
    if medium.get("position"):
        fields["disc_number"] = str(medium["position"])

    return {
        "id": str(recording.get("id") or ""),
        "title": title,
        "artist": artist,
        "album": album,
        "duration": int(recording.get("length") or 0),
        "date": date,
        "trackNumber": str(track.get("number") or ""),
        "discNumber": str(medium.get("position") or ""),
        "picUrl": cover,
        "fields": fields,
        "internal": {
            "mb_recording": str(recording.get("id") or ""),
            "mb_release": release_id,
        },
    }


def _enrich_song(song, timeout=None, separator="/"):
    recording_id = (song.get("internal") or {}).get("mb_recording")
    if not recording_id:
        return
    detail = _request(
        "/recording/" + recording_id,
        {"inc": "work-rels+genres"},
        timeout=timeout,
        cache_key="recording:" + recording_id,
    )
    if not isinstance(detail, dict):
        return
    genres = _extract_genres(detail)
    if genres:
        song["fields"]["genre"] = separator.join(genres)

    work_id = _extract_work_mbid(detail)
    if not work_id:
        return
    work = _request(
        "/work/" + work_id,
        {"inc": "artist-rels"},
        timeout=timeout,
        cache_key="work:" + work_id,
    )
    if not isinstance(work, dict):
        return
    composers, lyricists = _extract_credits(work)
    if composers:
        song["fields"]["composer"] = separator.join(composers)
    if lyricists:
        song["fields"]["lyricist"] = separator.join(lyricists)


def search_songs(keyword="", page=1, page_size=20, timeout=None,
                 separator="/", enrich=False, enrich_limit=5,
                 title="", artist=""):
    """搜索 MusicBrainz recording；支持关键词和结构化歌名/歌手查询。"""
    keyword = str(keyword or "").strip()
    title = str(title or "").strip()
    artist = str(artist or "").strip()
    if not keyword and not title and not artist:
        return []
    query = (_build_structured_query(title, artist)
             if title or artist else _build_query(keyword))
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 100))
    data = _request(
        "/recording/",
        {
            "query": query,
            "limit": page_size,
            "offset": (page - 1) * page_size,
        },
        timeout=timeout,
    )
    recordings = data.get("recordings") if isinstance(data, dict) else None
    if not isinstance(recordings, list):
        return []
    songs = [
        _map_recording(item, separator)
        for item in recordings
        if isinstance(item, dict) and item.get("id") and item.get("title")
    ]
    if enrich:
        for song in songs[:max(1, int(enrich_limit or 5))]:
            try:
                _enrich_song(song, timeout=timeout, separator=separator)
            except Exception:
                # 详情补全失败不影响基础搜索结果。
                continue
    return songs


def search_covers(keyword="", search_type=0, page=1, page_size=5, timeout=None,
                  separator="/", title="", artist="", song=None):
    """按歌名/歌手搜索发行版封面，过滤元数据不完整的候选。"""
    song = song if isinstance(song, dict) else {}
    title = str(title or song.get("title") or "").strip()
    artist = str(artist or song.get("artist") or "").strip()
    songs = search_songs(
        keyword, page=page, page_size=page_size, timeout=timeout,
        separator=separator, enrich=False, title=title, artist=artist,
    )
    return [
        item for item in songs
        if item.get("picUrl") and item.get("title") and item.get("artist")
        and item.get("album") and item.get("date")
    ]


if __name__ == "__main__":
    pass
