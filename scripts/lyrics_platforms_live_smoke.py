#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""7 个歌词来源的真实线上接口冒烟测试；Spotify 需要显式提供 SPOTIFY_SP_DC。"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.server.search.platforms import (
    amll, lrclib, musixmatch, petitlyrics, simpmusic, spotify, unison,
)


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
    lrclib_songs = check_search("LRCLIB", lrclib, common)
    check_lyrics("LRCLIB", lrclib, lrclib_songs[0])

    simpmusic_songs = check_search("SimpMusic", simpmusic, common)
    check_lyrics("SimpMusic", simpmusic, simpmusic_songs[0])

    unison_songs = check_search("Unison", unison, common)
    check_lyrics("Unison", unison, unison_songs[0])

    amll_songs = check_search("AMLL", amll, title="Shape of You", artist="Ed Sheeran")
    check_lyrics("AMLL", amll, amll_songs[0])

    # Musixmatch 的 guest token 服务可能按出口 IP 限制；有令牌时必须完整测试搜索和歌词。
    if musixmatch._token({}, timeout=20):
        mxm_songs = check_search("Musixmatch", musixmatch, common)
        check_lyrics("Musixmatch", musixmatch, mxm_songs[0])
    else:
        print("Musixmatch：跳过真实接口测试（上游未向 CI 出口签发 guest token）；配置 MUSIXMATCH_USERTOKEN 后可完整验证。", flush=True)

    petit_song = {"title": "Lemon", "artist": "米津玄師", "album": "BOOTLEG", "date": "2018"}
    check_lyrics("PetitLyrics", petitlyrics, petit_song)

    if os.environ.get("SPOTIFY_SP_DC"):
        spotify_songs = check_search("Spotify", spotify, common)
        check_lyrics("Spotify", spotify, spotify_songs[0])
    else:
        print("Spotify：跳过真实认证测试（未配置 SPOTIFY_SP_DC）；认证和歌词解析由单元测试覆盖。", flush=True)


if __name__ == "__main__":
    main()
