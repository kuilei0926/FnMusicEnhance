#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LrcShare 真实线上接口冒烟测试。"""
import sys
import urllib.error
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
    with lrcshare._cache_lock:
        lrcshare._cached_session = str(data["session_token"])
        lrcshare._cached_session_expiry = __import__("time").time() + lrcshare.SESSION_TTL
        lrcshare._cached_catalog = data
        lrcshare._cached_catalog_expiry = __import__("time").time() + lrcshare.CATALOG_TTL
    catalog_text = str(data.get("text") or "").lower()
    print(
        "认证：catalog 成功；目录文本长度=%d；命中晴天=%s；命中周杰伦=%s" % (
            len(catalog_text), "晴天" in catalog_text, "周杰伦" in catalog_text,
        ), flush=True
    )


def _verify_cover(url):
    assert url.startswith(("https://", "http://")), "封面地址不是 HTTP(S) URL"
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Referer": "https://api.lrcshare.com/",
    }
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            image_data = response.read(64)
            content_type = response.headers.get("Content-Type", "")
            assert response.status == 200 and image_data, "封面图片响应为空"
            assert content_type.lower().startswith("image/"), (
                "封面 Content-Type 异常：%s" % content_type
            )
            print("封面：下载成功，Content-Type=%s" % content_type, flush=True)
    except urllib.error.HTTPError as error:
        if error.code != 403:
            raise
        # 部分图床对 GitHub Actions 出口 IP/Referer 做防盗链；搜索 API 已返回有效封面 URL。
        print("封面：API 已返回图片地址，但图床对 CI 请求返回 HTTP 403（防盗链限制）。",
              flush=True)


def main():
    _preflight()
    keyword = "晴天"
    if not lrcshare._catalog_allows(keyword, timeout=20):
        keyword = "周杰伦"
    if not lrcshare._catalog_allows(keyword, timeout=20):
        raise AssertionError("LrcShare catalog 目录快照未命中测试关键词")

    raw_items = lrcshare._search_raw(
        keyword=keyword, page=1, page_size=10, timeout=20
    )
    print("搜索接口诊断：关键词=%s，原始 items=%d" % (
        keyword, len(raw_items)
    ), flush=True)
    songs = lrcshare.search_songs(
        keyword, page=1, page_size=10, timeout=20, enrich=True
    )
    assert songs, "LrcShare 歌曲搜索接口无结果"
    print("歌曲搜索：成功，返回 %d 条；样例=%s / ID=%s" % (
        len(songs), songs[0]["title"], songs[0]["id"]
    ), flush=True)

    cover_song = next((song for song in songs if song.get("picUrl")), None)
    assert cover_song, "LrcShare 搜索结果没有封面地址"
    _verify_cover(cover_song["picUrl"])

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
