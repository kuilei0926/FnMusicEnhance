#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
search.sources - 搜索平台注册表（元数据）。
每个平台声明能力及默认配置；impl 由 search.platforms 在导入时填充。
"""

SOURCE_REGISTRY = {
    "netease": {"name": "网易云音乐", "capabilities": ["searchSongs", "searchCovers", "getLyrics"], "searchTypes": {"song": 1, "artist": 100, "album": 10}, "defaultSearchType": 1, "config": {}, "impl": None},
    "qq": {"name": "QQ音乐", "capabilities": ["searchSongs", "searchCovers", "getLyrics"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {}, "impl": None},
    "kugou": {"name": "酷狗音乐", "capabilities": ["searchSongs", "searchCovers", "getLyrics"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {}, "impl": None},
    "soda": {"name": "汽水音乐", "capabilities": ["searchSongs", "searchCovers", "getLyrics"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {}, "impl": None},
    "kuwo": {"name": "酷我音乐", "capabilities": ["searchSongs", "searchCovers", "getLyrics"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {}, "impl": None},
    "apple": {"name": "Apple Music", "capabilities": ["searchSongs", "searchCovers", "getLyrics"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {"region": "cn"}, "impl": None},
    "musicbrainz": {"name": "MusicBrainz", "capabilities": ["searchSongs", "searchCovers"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {}, "impl": None},
    "lrcshare": {"name": "LrcShare", "capabilities": ["searchSongs", "searchCovers", "getLyrics"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {}, "impl": None},
    "lrclib": {"name": "LRCLIB", "capabilities": ["searchSongs", "getLyrics"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {}, "impl": None},
    "musixmatch": {"name": "Musixmatch", "capabilities": ["searchSongs", "searchCovers", "getLyrics"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {}, "impl": None},
    "petitlyrics": {"name": "PetitLyrics", "capabilities": ["getLyrics"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {}, "impl": None},
    "simpmusic": {"name": "SimpMusic", "capabilities": ["searchSongs", "getLyrics"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {}, "impl": None},
    "spotify": {"name": "Spotify", "capabilities": ["searchSongs", "searchCovers", "getLyrics"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {}, "impl": None},
    "unison": {"name": "Unison", "capabilities": ["searchSongs", "getLyrics"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {}, "impl": None},
    "amll": {"name": "AMLL", "capabilities": ["searchSongs", "getLyrics"], "searchTypes": {"song": 0, "artist": 0, "album": 0}, "defaultSearchType": 0, "config": {}, "impl": None},
}


def list_sources():
    result = []
    for sid, meta in SOURCE_REGISTRY.items():
        result.append({
            "id": sid, "name": meta["name"],
            "capabilities": list(meta["capabilities"]),
            "searchTypes": dict(meta["searchTypes"]),
            "defaultSearchType": meta["defaultSearchType"],
            "config": dict(meta.get("config") or {}),
        })
    return result


def has_capability(sid, capability):
    meta = SOURCE_REGISTRY.get(sid)
    return bool(meta and capability in meta["capabilities"])
