#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LRCLIB 歌曲搜索与同步/纯文本歌词。"""
from urllib.parse import quote
from .. import net
from ._lyrics_common import map_song, best_match, make_lyrics

BASE_URL = "https://lrclib.net/api"
HEADERS = {"Accept": "application/json", "User-Agent": "FnMusicEnhance/1.0 (https://github.com/kuilei0926/FnMusicEnhance)"}


def _search(keyword="", title="", artist="", timeout=None):
    params = {}
    if title:
        params["track_name"] = title
        if artist:
            params["artist_name"] = artist
    elif keyword:
        params["q"] = keyword
    else:
        return []
    data = net.get_json(BASE_URL + "/search", params=params, headers=HEADERS, timeout=timeout)
    return data if isinstance(data, list) else []


def _map(item):
    title = str(item.get("trackName") or item.get("name") or "")
    song_id = str(item.get("id") or "")
    return map_song(song_id, title, item.get("artistName"), item.get("albumName"),
                    int(float(item.get("duration") or 0) * 1000),
                    item.get("releaseDate") or item.get("firstReleaseDate"),
                    internal={"lrclib_id": song_id, "instrumental": bool(item.get("instrumental"))})


def search_songs(keyword="", page=1, page_size=20, timeout=None, title="", artist="", **kwargs):
    items = _search(str(keyword or "").strip(), str(title or "").strip(),
                    str(artist or "").strip(), timeout)
    start = max(0, int(page or 1) - 1) * max(1, int(page_size or 20))
    return [_map(x) for x in items[start:start + max(1, int(page_size or 20))]
            if isinstance(x, dict) and x.get("id") and (x.get("trackName") or x.get("name"))]


def search_covers(*args, **kwargs):
    return []


def get_lyrics(song, timeout=None):
    if isinstance(song, dict) and "song" in song:
        request = song
        song = request.get("song") or {}
    else:
        request = {}
    internal = song.get("internal") or {}
    song_id = internal.get("lrclib_id") or song.get("id")
    item = None
    if song_id and str(song_id).isdigit():
        item = net.get_json(BASE_URL + "/get/" + quote(str(song_id), safe=""),
                            headers=HEADERS, timeout=timeout)
    if not isinstance(item, dict) or item.get("statusCode") == 404:
        matches = _search(title=song.get("title", ""), artist=song.get("artist", ""),
                          keyword=request.get("keyword", ""), timeout=timeout)
        item = best_match(song, matches, "trackName", "artistName", "duration")
    if not isinstance(item, dict) or item.get("instrumental"):
        return {"original": [], "translated": [], "romanization": []}
    value = item.get("syncedLyrics") or item.get("plainLyrics") or ""
    result = make_lyrics({**song, "title": item.get("trackName") or song.get("title"),
                          "artist": item.get("artistName") or song.get("artist"),
                          "album": item.get("albumName") or song.get("album"),
                          "date": item.get("releaseDate") or item.get("firstReleaseDate") or song.get("date")},
                         value, word_tags=bool(item.get("syncedLyrics")))
    return result or {"original": [], "translated": [], "romanization": []}
