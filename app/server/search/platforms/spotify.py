#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Spotify Web Player 搜索与歌词适配，需要 config.sp_dc 或 SPOTIFY_SP_DC。"""
import hashlib
import hmac
import json
import os
import time
from .. import net
from ._lyrics_common import map_song

SECRETS_URL = "https://raw.githubusercontent.com/xyloflake/spot-secrets-go/refs/heads/main/secrets/secretDict.json"
TOKEN_URL = "https://open.spotify.com/api/token"
TIME_URL = "https://open.spotify.com/api/server-time"
GRAPHQL_URL = "https://api-partner.spotify.com/pathfinder/v2/query"
LYRICS_URL = "https://spclient.wg.spotify.com/color-lyrics/v2/track/"
CLIENT_VERSION = "1.2.57.183.g8c1b7eb0"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36"
SEARCH_HASHES = ["0dff51c99e552b992377a2a6f40d213dc42b62db86ca0bcf16cf3934aec1aae6",
                 "75bbf6bfcfdf85b8fc828417bfad92b7cd66bf7f556d85670f4da8292373ebec"]
_FALLBACK_SECRET = "".join(map(chr, [99,111,47,88,49,56,118,65,52,67,50,104,117,101,55,94,95,75,94,49,69,36,85,64,74,60]))
_token_cache = {}


def _sp_dc(config):
    return str((config or {}).get("sp_dc") or os.environ.get("SPOTIFY_SP_DC") or "").strip()


def _secret(timeout=None):
    try:
        data = net.get_json(SECRETS_URL, headers={"User-Agent": UA}, timeout=timeout or 15)
        if isinstance(data, dict) and data:
            version = max((int(x) for x in data if str(x).isdigit()), default=0)
            values = data.get(str(version))
            if isinstance(values, list) and values:
                return "".join(str(int(v) ^ ((i % 33) + 9)) for i, v in enumerate(values)), str(version)
    except Exception:
        pass
    return _FALLBACK_SECRET, "19"


def _totp(secret, timestamp_ms):
    counter = int(timestamp_ms // 30000)
    digest = hmac.new(secret.encode("latin1"), counter.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = int.from_bytes(digest[offset:offset + 4], "big") & 0x7fffffff
    return str(number % 1000000).zfill(6)


def _access_token(sp_dc, timeout=None):
    key = sp_dc[:8]
    cached = _token_cache.get(key)
    if cached and cached[1] > time.time():
        return cached[0]
    server = net.get_json(TIME_URL, headers={"User-Agent": UA, "Cookie": "sp_dc=" + sp_dc}, timeout=timeout or 10)
    now_ms = float((server or {}).get("serverTime") or time.time()) * 1000
    secret, version = _secret(timeout)
    totp = _totp(secret, now_ms)
    data = net.get_json(TOKEN_URL, params={"reason": "init", "productType": "web-player",
        "totp": totp, "totpVer": version, "totpServer": totp},
        headers={"User-Agent": UA, "Accept": "application/json", "App-Platform": "WebPlayer",
                 "Referer": "https://open.spotify.com/", "Cookie": "sp_dc=" + sp_dc},
        timeout=timeout or 15)
    token = str((data or {}).get("accessToken") or "")
    if token:
        _token_cache[key] = (token, time.time() + max(60, int((data or {}).get("expiresIn") or 3600) - 60))
    return token


def _search_track(sp_dc, title, artist="", timeout=None):
    token = _access_token(sp_dc, timeout)
    if not token:
        return None
    query = (title + " " + artist).strip()
    for digest in SEARCH_HASHES:
        body = {"extensions": {"persistedQuery": {"sha256Hash": digest, "version": 1}},
                "operationName": "searchDesktop",
                "variables": {"searchTerm": query, "limit": 5, "numberOfTopResults": 5, "offset": 0}}
        data = net.post_json_parsed(GRAPHQL_URL, body,
            headers={"User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json",
                     "Authorization": "Bearer " + token, "app-platform": "WebPlayer",
                     "Referer": "https://open.spotify.com/", "Origin": "https://open.spotify.com",
                     "spotify-app-version": CLIENT_VERSION}, timeout=timeout or 20)
        result = (data or {}).get("data") or {}
        block = result.get("searchV2") or result.get("search") or {}
        tracks = (block.get("tracks") or {}).get("items") or []
        for wrapper in tracks if isinstance(tracks, list) else []:
            node = wrapper.get("data") if isinstance(wrapper, dict) else None
            node = node or wrapper
            if not isinstance(node, dict):
                continue
            track_id = node.get("id") or str(node.get("uri") or "").replace("spotify:track:", "")
            if not track_id:
                continue
            artists = []
            for item in node.get("artists") or []:
                name = item.get("name") or ((item.get("profile") or {}).get("name"))
                if name:
                    artists.append(name)
            album_node = node.get("albumOf") or node.get("album") or {}
            images = album_node.get("images") or []
            cover = max(images, key=lambda x: int(x.get("width") or 0)).get("url", "") if images else ""
            return {"id": str(track_id), "title": node.get("name") or title,
                    "artist": " / ".join(artists) or artist, "album": album_node.get("name") or "",
                    "cover": cover}
    return None


def search_songs(keyword="", page=1, page_size=20, timeout=None, title="", artist="", config=None, **kwargs):
    sp_dc = _sp_dc(config)
    query = str(title or keyword or "").strip()
    if not sp_dc or not query:
        return []
    hit = _search_track(sp_dc, query, str(artist or ""), timeout)
    if not hit:
        return []
    return [map_song(hit["id"], hit["title"], hit["artist"], hit["album"], cover=hit["cover"],
                     internal={"spotify_id": hit["id"]})]


def search_covers(keyword="", search_type=0, page=1, page_size=5, timeout=None, title="", artist="", config=None, **kwargs):
    return [x for x in search_songs(keyword, page, page_size, timeout, title, artist, config) if x.get("picUrl")]


def _parse_spotify_lyrics(data):
    lyrics = (data or {}).get("lyrics") or {}
    sync_type = str(lyrics.get("syncType") or "UNSYNCED")
    rows = []
    source = lyrics.get("lines") or []
    for item in source:
        body = str(item.get("words") or "").strip()
        if not body:
            continue
        start = int(float(item.get("startTimeMs") or 0))
        end = start + 3000
        if sync_type == "SYLLABLE_SYNCED" and item.get("syllables"):
            words, offset = [], 0
            for syllable in item["syllables"]:
                count = int(syllable.get("numChars") or 0)
                if count <= 0:
                    continue
                while offset < len(body) and body[offset].isspace():
                    offset += 1
                part = body[offset:offset + count]
                if part:
                    ws = int(float(syllable.get("startTimeMs") or start))
                    we = int(float(syllable.get("endTimeMs") or ws + 1))
                    words.append([ws, max(ws + 1, we), part])
                offset += count
            rows.append([start, end, words or body])
        else:
            rows.append([start, end, body])
    rows.sort(key=lambda x: x[0])
    for i in range(len(rows) - 1):
        if rows[i][1] <= rows[i][0] + 3000:
            rows[i][1] = max(rows[i][0] + 1, rows[i + 1][0])
    return rows


def get_lyrics(song, timeout=None):
    request = song if isinstance(song, dict) and "song" in song else {}
    song = request.get("song") or song
    if not isinstance(song, dict):
        return {"original": []}
    config = request.get("config") or {}
    sp_dc = _sp_dc(config)
    if not sp_dc:
        return {"original": []}
    track_id = str((song.get("internal") or {}).get("spotify_id") or "")
    if not track_id:
        hit = _search_track(sp_dc, song.get("title", ""), song.get("artist", ""), timeout)
        track_id = hit.get("id") if hit else ""
    if not track_id:
        return {"original": []}
    token = _access_token(sp_dc, timeout)
    data = net.get_json(LYRICS_URL + track_id, params={"format": "json", "market": "from_token"},
                        headers={"User-Agent": UA, "Authorization": "Bearer " + token,
                                 "app-platform": "WebPlayer", "Accept": "application/json"},
                        timeout=timeout or 20)
    original = _parse_spotify_lyrics(data)
    if not original:
        return {"original": []}
    return {"type": "structured", "tags": {"ti": song.get("title", ""),
            "ar": song.get("artist", ""), "al": song.get("album", song.get("title", "")),
            "date": song.get("date", "0000")}, "original": original}
