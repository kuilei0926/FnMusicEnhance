#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AMLL 歌词搜索与 TTML 获取。"""
from .. import net
from ._lyrics_common import map_song, make_lyrics

BASE_URL = "https://api.amll.dev/v1/lyrics"
HEADERS = {"Accept": "application/json", "User-Agent": "FnMusicEnhance/1.0"}


def _search(keyword="", title="", artist="", timeout=None):
    params = {"musicName": title or keyword}
    if artist:
        params["artistName"] = artist
    if not params["musicName"]:
        return []
    data = net.get_json(BASE_URL + "/search", params=params, headers=HEADERS, timeout=timeout)
    body = data.get("data") if isinstance(data, dict) else None
    items = body.get("items") if isinstance(body, dict) else None
    if not items and keyword and not title:
        parts = str(keyword).split()
        if len(parts) >= 2:
            data = net.get_json(BASE_URL + "/search",
                                params={"artistName": parts[0], "musicName": " ".join(parts[1:])},
                                headers=HEADERS, timeout=timeout)
            body = data.get("data") if isinstance(data, dict) else None
            items = body.get("items") if isinstance(body, dict) else None
    return items if isinstance(items, list) else []


def _map(item):
    title = " / ".join(item.get("musicNames") or []) or item.get("musicName") or item.get("title") or ""
    artist = " / ".join(item.get("artistNames") or [])
    album = " / ".join(item.get("albumNames") or [])
    return map_song(item.get("id"), title, artist, album,
                    internal={"amll_id": str(item.get("id") or ""),
                              "isrc": "/".join(item.get("isrcs") or [])})


def search_songs(keyword="", page=1, page_size=20, timeout=None, title="", artist="", **kwargs):
    items = _search(str(keyword or "").strip(), str(title or "").strip(),
                    str(artist or "").strip(), timeout)
    return [_map(x) for x in items[:max(1, int(page_size or 20))]
            if isinstance(x, dict) and x.get("id") and (x.get("musicNames") or x.get("musicName") or x.get("title"))]


def search_covers(*args, **kwargs):
    return []


def _fetch(song_id, timeout=None):
    data = net.get_json(BASE_URL + "/get", params={"id": song_id, "format": "ttml"},
                        headers=HEADERS, timeout=timeout)
    return data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), dict) else None


def get_lyrics(song, timeout=None):
    request = song if isinstance(song, dict) and "song" in song else {}
    song = request.get("song") or song
    if not isinstance(song, dict):
        return {"original": []}
    internal = song.get("internal") or {}
    song_id = internal.get("amll_id") or song.get("id")
    data = _fetch(song_id, timeout) if str(song_id or "").isdigit() else None
    if not data:
        items = _search(title=song.get("title", ""), artist=song.get("artist", ""),
                        keyword=request.get("keyword", ""), timeout=timeout)
        best = max(items, key=lambda item: (
            (1 if song.get("title", "").casefold() in " ".join(item.get("musicNames") or []).casefold() else 0)
            + (1 if song.get("artist", "").casefold() in " ".join(item.get("artistNames") or []).casefold() else 0)
        ), default=None)
        if best:
            data = _fetch(best.get("id"), timeout)
    lyrics = (data or {}).get("lyrics", "")
    return make_lyrics(song, lyrics, word_tags=True) or {"original": []}
