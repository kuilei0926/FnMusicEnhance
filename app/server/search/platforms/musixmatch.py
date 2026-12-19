#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Musixmatch 歌曲、封面和歌词适配；优先使用 usertoken 配置或环境变量，否则获取 guest token。"""
import json
import os
import threading
import time
from .. import net
from ._lyrics_common import map_song, make_lyrics

BASE_URL = "https://apic.musixmatch.com/ws/1.1/"
APP_ID = "android-player-v1.0"
UA = "Dalvik/2.1.0 (Linux; U; Android 17)"
COOKIE = "AWSELB=0; AWSELBCORS=0"
_token_lock = threading.RLock()
_cached_token = ""


def _api(endpoint, params=None, timeout=None):
    query = dict(params or {})
    query.update({"format": "json", "app_id": APP_ID})
    return net.get_json(BASE_URL + endpoint, params=query,
                        headers={"User-Agent": UA, "Accept": "application/json", "Cookie": COOKIE},
                        timeout=timeout)


def _token(request, timeout=None):
    global _cached_token
    config = request.get("config") if isinstance(request, dict) else {}
    user_token = str((config or {}).get("usertoken") or os.environ.get("MUSIXMATCH_USERTOKEN") or "").strip()
    if user_token:
        return user_token
    with _token_lock:
        if _cached_token:
            return _cached_token
        root = _api("token.get", {"user_language": "en", "t": int(time.time() * 1000)}, timeout)
        body = ((root or {}).get("message") or {}).get("body") or {}
        value = str(body.get("user_token") or "").strip()
        if value and not set(value) <= {"0"}:
            _cached_token = value
        return _cached_token


def _status(root):
    return (((root or {}).get("message") or {}).get("header") or {}).get("status_code")


def _track(item):
    cover = (item.get("album_coverart_800x800") or item.get("album_coverart_500x500")
             or item.get("album_coverart_350x350") or item.get("album_coverart_100x100")
             or item.get("album_coverart_url") or "").replace("http:", "https:")
    if "nocover." in cover.lower():
        cover = ""
    date = str(item.get("first_release_date") or item.get("track_release_date") or "")
    song_id = str(item.get("track_id") or "")
    return map_song(song_id, item.get("track_name"), item.get("artist_name"),
                    item.get("album_name"), int(float(item.get("track_length") or 0) * 1000),
                    date, cover, {"track_id": song_id})


def search_songs(keyword="", page=1, page_size=20, timeout=None, title="", artist="", config=None, **kwargs):
    request = {"config": config or {}}
    token = _token(request, timeout)
    if not token:
        return []
    root = _api("track.search", {"q_track": title or keyword, "q_artist": artist,
        "q_album": "", "page": max(1, int(page or 1)),
        "page_size": max(1, min(int(page_size or 20), 100)),
        "f_has_lyrics": 1, "s_track_rating": "desc", "usertoken": token}, timeout)
    if _status(root) != 200:
        return []
    items = (((root.get("message") or {}).get("body") or {}).get("track_list") or [])
    return [_track(x["track"]) for x in items if isinstance(x, dict)
            and isinstance(x.get("track"), dict) and x["track"].get("track_id")]


def search_covers(keyword="", search_type=0, page=1, page_size=5, timeout=None, title="", artist="", config=None, **kwargs):
    return [x for x in search_songs(keyword, page, page_size, timeout, title, artist, config)
            if x.get("picUrl") and x.get("title") and x.get("artist") and x.get("album") and x.get("date")]


def _dig(root, *keys):
    for key in keys:
        if not isinstance(root, dict):
            return None
        root = root.get(key)
    return root


def _parse_richsync(body):
    try:
        entries = json.loads(str(body or ""))
    except (TypeError, ValueError):
        return []
    if not isinstance(entries, list):
        return []
    rows = []
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("ts") is None:
            continue
        start = round(float(entry["ts"]) * 1000)
        chunks = entry.get("l") if isinstance(entry.get("l"), list) else []
        words = []
        for chunk in chunks:
            if not isinstance(chunk, dict):
                continue
            body_text = str(chunk.get("c") or "").strip()
            if body_text:
                words.append([round((float(entry["ts"]) + float(chunk.get("o") or 0)) * 1000), 0, body_text])
        if not words and entry.get("x"):
            words.append([start, 0, str(entry["x"]).strip()])
        if words:
            rows.append([start, 0, words])
    rows.sort(key=lambda row: row[0])
    for i, row in enumerate(rows):
        end = rows[i + 1][0] if i + 1 < len(rows) else row[2][-1][0] + 3000
        row[1] = max(row[0] + 1, end)
        for j, word in enumerate(row[2]):
            word[1] = max(word[0] + 1, row[2][j + 1][0] if j + 1 < len(row[2]) else end)
    return rows


def get_lyrics(song, timeout=None):
    request = song if isinstance(song, dict) and "song" in song else {}
    song = request.get("song") or song
    if not isinstance(song, dict):
        return {"original": []}
    token = _token(request, timeout)
    if not token:
        return {"original": []}
    track_id = str((song.get("internal") or {}).get("track_id") or song.get("id") or "")
    params = {"namespace": "lyrics_richsynched", "optional_calls": "track.richsync",
              "user_language": "en", "f_subtitle_length_max_deviation": 40,
              "subtitle_format": "lrc", "usertoken": token}
    if track_id:
        params["track_id"] = track_id
    else:
        params.update({"q_track": song.get("title", ""), "q_artist": song.get("artist", ""),
                       "q_album": song.get("album", "")})
    root = _api("macro.subtitles.get", params, timeout)
    if _status(root) != 200:
        return {"original": []}
    lrc_list = _dig(root, "message", "body", "macro_calls", "track.subtitles.get",
                    "message", "body", "subtitle_list")
    lrc = str((lrc_list[0].get("subtitle") or {}).get("subtitle_body") or "") if isinstance(lrc_list, list) and lrc_list else ""
    rich = _dig(root, "message", "body", "macro_calls", "track.richsync.get",
                "message", "body", "richsync", "richsync_body")
    original = _parse_richsync(rich) if rich else []
    if original:
        return {"type": "structured", "tags": {"ti": song.get("title", ""),
                "ar": song.get("artist", ""), "al": song.get("album", song.get("title", "")),
                "date": str(song.get("date") or (song.get("fields") or {}).get("date") or "")},
                "original": original}
    return make_lyrics(song, lrc) or {"original": []}
