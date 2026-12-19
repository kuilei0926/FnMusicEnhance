#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MusicBrainz 真实线上 API 冒烟测试。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.server.search.platforms import musicbrainz


def main():
    songs = musicbrainz.search_songs(
        "Daft Punk One More Time", page=1, page_size=5, timeout=25,
    )
    assert songs, "MusicBrainz recording 搜索无结果"
    song = songs[0]
    assert song.get("id") and song.get("title"), "搜索结果缺少 recording MBID 或标题"
    print("歌曲搜索：成功，返回 %d 条；样例=%s / %s" % (
        len(songs), song["title"], song["id"],
    ), flush=True)

    cover_song = next((item for item in songs if item.get("picUrl")), None)
    assert cover_song, "搜索结果没有关联发行版封面 URL"
    print("封面地址：%s" % cover_song["picUrl"], flush=True)

    # 单独验证详情接口和关联关系；不强制要求每条录音都有 work/genre。
    detail = musicbrainz._request(
        "/recording/" + song["id"],
        {"inc": "work-rels+genres"},
        timeout=25,
        cache_key="smoke-recording:" + song["id"],
    )
    assert isinstance(detail, dict) and detail.get("id") == song["id"], (
        "MusicBrainz recording 详情请求失败"
    )
    print("录音详情：成功；流派数=%d；关联 work=%s" % (
        len(detail.get("genres") or []),
        musicbrainz._extract_work_mbid(detail) or "无",
    ), flush=True)


if __name__ == "__main__":
    main()
