#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LrcShare 真实线上接口冒烟测试。"""
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.server.search import net
from app.server.search.platforms import lrcshare


def _preflight():
    headers = {"Accept": "application/json", "X-API-Key": lrcshare._api_key()}
    catalog, meta = net.get_json_detailed(
        lrcshare.BASE_URL + "/catalog",
        headers=headers,
        timeout=20,
        context={"operation": "LrcShareSmokeCatalog"},
    )
    if not meta.get("ok"):
        raise AssertionError(
            "LrcShare catalog 请求失败：HTTP=%s，错误=%s，原因=%s，响应=%s" % (
                meta.get("httpStatus"), meta.get("errorType"),
                meta.get("reason"), str(meta.get("bodyPreview") or "")[:200],
            )
        )
    data = catalog.get("data") if isinstance(catalog, dict) else None
    if not isinstance(data, dict) or not data.get("session_token"):
        raise AssertionError(
            "LrcShare catalog 响应缺少 session_token；code=%s，data_keys=%s" % (
                catalog.get("code") if isinstance(catalog, dict) else None,
                sorted(data.keys()) if isinstance(data, dict) else None,
            )
        )
    print("认证：catalog 成功，已取得 session token。", flush=True)


def main():
    _preflight()
    songs = lrcshare.search_songs(
        "晴天", page=1, page_size=10, timeout=20, enrich=True
    )
    assert songs, (
        "LrcShare 歌曲搜索无结果；请检查 API Key 是否有效及该关键词是否命中"
    )
    print("歌曲搜索：成功，返回 %d 条；样例=%s / ID=%s" % (
        len(songs), songs[0]["title"], songs[0]["id"]
    ), flush=True)

    cover_song = next((song for song in songs if song.get("picUrl")), None)
    assert cover_song, "LrcShare 搜索结果没有封面地址"
    request = urllib.request.Request(
        cover_song["picUrl"],
        headers={"User-Agent": "Mozilla/5.0", "Referer": "https://lrcshare.com/"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        image_data = response.read(64)
        content_type = response.headers.get("Content-Type", "")
        assert response.status == 200 and image_data, "封面图片请求失败"
        assert content_type.lower().startswith("image/"), (
            "封面 Content-Type 异常：%s" % content_type
        )
    print("封面：成功，Content-Type=%s" % content_type, flush=True)

    lyric_result = None
    lyric_song = None
    for song in songs[:10]:
        result = lrcshare.get_lyrics(song, timeout=20)
        if result.get("original"):
            lyric_result, lyric_song = result, song
            break
    assert lyric_result, "搜索结果中前 10 首均未取得非空歌词"
    print("歌词：成功，原文 %d 行、翻译 %d 行、音译 %d 行；歌曲=%s / ID=%s" % (
        len(lyric_result["original"]),
        len(lyric_result.get("translated") or []),
        len(lyric_result.get("romanization") or []),
        lyric_song["title"], lyric_song["id"],
    ), flush=True)


if __name__ == "__main__":
    main()
