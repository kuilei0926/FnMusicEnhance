#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unison / BetterLyrics 搜索与 TTML 歌词适配。"""
from urllib.parse import urlencode
from .. import net
from ._lyrics_common import map_song, best_match, make_lyrics

BASE_URL = "https://unison.betterlyrics.org"
HEADERS = {"Accept": "application/json", "User-Agent": "FnMusicEnhance/1.0"}


def _search(keyword="", title="", artist="", timeout=None):
    query = " ".join(x for x in (title or keyword, artist) if x).strip()
    if not query:
        return []
    data = net.get_json(BASE_URL + "/lyrics/search", params={"q": query, "limit": 10},
                        headers=HEADERS, timeout=timeout)
    items = data.get("data") if isinstance(data, dict) else None
    return items if isinstance(items, list) else []


def _map(item):
    video_id = str(item.get("videoId") or "")
    item_id = str(item.get("id") or "")
    return map_song(video_id or item_id, item.get("song"), item.get("artist"),
                    item.get("album"), int(float(item.get("duration") or 0) * 1000),
                    internal={"unison_video_id": video_id, "unison_id": item_id})


def search_songs(keyword="", page=1, page_size=20, timeout=None, title="", artist="", **kwargs):
    items = _search(str(keyword or "").strip(), str(title or "").strip(),
                    str(artist or "").strip(), timeout)
    return [_map(x) for x in items[:max(1, int(page_size or 20))]
            if isinstance(x, dict) and (x.get("videoId") or x.get("id")) and x.get("song")]


def search_covers(*args, **kwargs):
    return []


def _fetch(params, timeout=None):
    data = net.get_json(BASE_URL + "/lyrics", params=params, headers=HEADERS, timeout=timeout)
    return data.get("data") if isinstance(data, dict) and data.get("success") else None


def get_lyrics(song, timeout=None):
    request = song if isinstance(song, dict) and "song" in song else {}
    song = request.get("song") or song
    if not isinstance(song, dict):
        return {"original": []}
    internal = song.get("internal") or {}
    video_id = internal.get("unison_video_id")
    data = _fetch({"v": video_id}, timeout) if video_id else None
    if not data or not data.get("lyrics"):
        items = _search(title=song.get("title", ""), artist=song.get("artist", ""),
                        keyword=request.get("keyword", ""), timeout=timeout)
        best = best_match(song, items, "song", "artist", "duration")
        if best and best.get("videoId"):
            data = _fetch({"v": best["videoId"]}, timeout)
        if not data or not data.get("lyrics"):
            params = {"song": song.get("title", "")}
            for key in ("artist", "album"):
                if song.get(key):
                    params[key] = song[key]
            if song.get("duration"):
                params["duration"] = round(float(song["duration"]) / 1000)
            data = _fetch(params, timeout)
    result = make_lyrics({**song, "title": (data or {}).get("song") or song.get("title"),
                          "artist": (data or {}).get("artist") or song.get("artist"),
                          "album": (data or {}).get("album") or song.get("album")},
                         (data or {}).get("lyrics", ""), word_tags=True)
    return result or {"original": []}
