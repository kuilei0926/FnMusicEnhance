#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SimpMusic 歌曲搜索与歌词适配。"""
from urllib.parse import quote
from .. import net
from ._lyrics_common import map_song, best_match, make_lyrics

BASE_URL = "https://api-lyrics.simpmusic.org/v1"
HEADERS = {"Accept": "application/json", "User-Agent": "SimpMusicLyrics/1.0"}


def _search(keyword="", title="", artist="", timeout=None):
    query = " ".join(x for x in (title or keyword, artist) if x).strip()
    if not query:
        return []
    data = net.get_json(BASE_URL + "/search", params={"q": query, "limit": 10},
                        headers=HEADERS, timeout=timeout)
    items = data.get("data") if isinstance(data, dict) else None
    return items if isinstance(items, list) else []


def _map(item):
    video_id = str(item.get("videoId") or item.get("id") or "")
    return map_song(video_id, item.get("songTitle"), item.get("artistName"),
                    item.get("albumName"), int(float(item.get("durationSeconds") or 0) * 1000),
                    internal={"simpmusic_video_id": str(item.get("videoId") or "")})


def search_songs(keyword="", page=1, page_size=20, timeout=None, title="", artist="", **kwargs):
    items = _search(str(keyword or "").strip(), str(title or "").strip(),
                    str(artist or "").strip(), timeout)
    return [_map(x) for x in items[:max(1, int(page_size or 20))]
            if isinstance(x, dict) and (x.get("videoId") or x.get("id")) and x.get("songTitle")]


def search_covers(*args, **kwargs):
    return []


def _entries(video_id, timeout=None):
    data = net.get_json(BASE_URL + "/" + quote(str(video_id), safe=""),
                        headers=HEADERS, timeout=timeout)
    entries = data.get("data") if isinstance(data, dict) and data.get("success") else None
    return entries if isinstance(entries, list) else []


def get_lyrics(song, timeout=None):
    request = song if isinstance(song, dict) and "song" in song else {}
    song = request.get("song") or song
    if not isinstance(song, dict):
        return {"original": []}
    video_id = (song.get("internal") or {}).get("simpmusic_video_id") or song.get("id")
    entries = _entries(video_id, timeout) if video_id else []
    if not entries:
        items = _search(title=song.get("title", ""), artist=song.get("artist", ""),
                        keyword=request.get("keyword", ""), timeout=timeout)
        best = best_match(song, items, "songTitle", "artistName", "durationSeconds")
        if best:
            video_id = best.get("videoId") or best.get("id")
            entries = _entries(video_id, timeout) if video_id else []
    def score(item):
        return (100 if item.get("richSyncLyrics") else 50 if item.get("syncedLyrics")
                else 10 if item.get("plainLyric") else 0) + int(item.get("vote") or 0)
    entry = max(entries, key=score, default=None)
    if not entry:
        return {"original": []}
    value = entry.get("richSyncLyrics") or entry.get("syncedLyrics") or entry.get("plainLyric") or ""
    result = make_lyrics(song, value, word_tags=bool(entry.get("richSyncLyrics")))
    return result or {"original": []}
