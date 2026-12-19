#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""五个可用歌词来源的真实线上接口冒烟测试。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.server.search.platforms import amll, lrclib, petitlyrics, simpmusic, unison


def check_search(name, module, keyword="", title="", artist=""):
    songs = module.search_songs(keyword, page=1, page_size=5, timeout=25,
                                title=title, artist=artist)
    assert songs, "%s 歌曲搜索无结果" % name
    song = songs[0]
    assert song.get("id") and song.get("title"), "%s 搜索结果缺少 ID/标题" % name
    print("%s 搜索：通过，%d 条；%s - %s" % (
        name, len(songs), song.get("title"), song.get("artist")), flush=True)
    return songs


def check_lyrics(name, module, song):
    result = module.get_lyrics(song, timeout=25)
    assert isinstance(result, dict) and result.get("original"), "%s 歌词接口未返回有效歌词" % name
    print("%s 歌词：通过，%d 行" % (name, len(result["original"])), flush=True)


def main():
    common = "Shape of You Ed Sheeran"
    for name, module in (("LRCLIB", lrclib), ("SimpMusic", simpmusic),
                         ("Unison", unison)):
        songs = check_search(name, module, common)
        check_lyrics(name, module, songs[0])

    songs = check_search("AMLL", amll, title="Shape of You", artist="Ed Sheeran")
    check_lyrics("AMLL", amll, songs[0])

    petit_song = {"title": "Lemon", "artist": "米津玄師", "album": "BOOTLEG", "date": "2018"}
    check_lyrics("PetitLyrics", petitlyrics, petit_song)


if __name__ == "__main__":
    main()
