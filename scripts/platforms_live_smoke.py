#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对网易云、QQ、酷狗、汽水和 Apple Music 执行真实接口冒烟测试。"""
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.server.search.platforms import apple, kugou, netease, qq, soda

TIMEOUT = 20
KEYWORD = "晴天"
PLATFORMS = [
    ("netease", "网易云音乐", netease, {}),
    ("qq", "QQ音乐", qq, {}),
    ("kugou", "酷狗音乐", kugou, {}),
    ("soda", "汽水音乐", soda, {}),
    ("apple", "Apple Music", apple, {"region": "cn"}),
]


def _call_with_retry(label, callback, attempts=2):
    last_error = None
    for attempt in range(attempts):
        try:
            return callback()
        except Exception as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(2)
    raise RuntimeError("%s 请求异常：%s: %s" % (
        label, type(last_error).__name__, last_error
    )) from last_error


def _lyrics_count(result):
    lines = result.get("original") if isinstance(result, dict) else None
    return len(lines) if isinstance(lines, list) else 0


def _search_diagnostic(platform_id, result):
    if platform_id == "soda":
        print("汽水接口诊断：%s" % getattr(result, "diagnostic", {}), flush=True)
    elif platform_id == "kugou":
        raw, meta = kugou.net.get_json_detailed(
            kugou.SEARCH_URL,
            params={
                "format": "json", "keyword": KEYWORD,
                "platform": "WebFilter", "page": 1, "pagesize": 10,
            },
            headers=kugou.HEADERS,
            timeout=TIMEOUT,
            context={"operation": "SmokeSearch", "platform": "kugou"},
        )
        payload = raw.get("data") if isinstance(raw, dict) else None
        print("酷狗接口诊断：%s；data_keys=%s" % (
            meta, sorted(payload.keys()) if isinstance(payload, dict) else None
        ), flush=True)


def _verify_cover(url, headers):
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        data = response.read(64)
        content_type = response.headers.get("Content-Type", "")
        assert response.status == 200, "封面 HTTP %s" % response.status
        assert data, "封面响应为空"
        assert content_type.lower().startswith("image/"), (
            "封面 Content-Type 异常：%s" % content_type
        )
        return content_type


def _run_platform(platform_id, name, module, kwargs):
    print("\n===== %s (%s) =====" % (name, platform_id), flush=True)

    songs = _call_with_retry(
        "%s 歌曲搜索" % name,
        lambda: module.search_songs(
            KEYWORD, page=1, page_size=10, timeout=TIMEOUT, **kwargs
        ),
    )
    if not songs:
        _search_diagnostic(platform_id, songs)
    assert isinstance(songs, (list, tuple)) and songs, (
        "%s 歌曲搜索没有返回结果" % name
    )
    candidates = [
        song for song in songs
        if isinstance(song, dict) and song.get("id")
    ]
    assert candidates, "%s 搜索结果没有可用歌曲 ID" % name
    print("歌曲搜索：成功，返回 %d 条；样例=%s / ID=%s" % (
        len(songs), candidates[0].get("title") or "-", candidates[0]["id"]
    ), flush=True)

    covers = _call_with_retry(
        "%s 封面搜索" % name,
        lambda: module.search_covers(
            KEYWORD, search_type=0, page=1, page_size=5,
            timeout=TIMEOUT, **kwargs
        ),
    )
    cover_items = [
        item for item in (covers or [])
        if isinstance(item, dict) and item.get("picUrl")
    ]
    if not cover_items:
        cover_items = [
            song for song in candidates if song.get("picUrl")
        ]
    assert cover_items, "%s 封面搜索没有返回可用图片地址" % name
    cover_url = cover_items[0]["picUrl"]
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                      "AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
        "Referer": "https://music.apple.com/" if platform_id == "apple"
                   else "https://y.qq.com/",
    }
    content_type = _call_with_retry(
        "%s 封面下载" % name,
        lambda: _verify_cover(cover_url, headers),
    )
    print("封面：成功，Content-Type=%s" % content_type, flush=True)

    lyric_success = None
    lyric_errors = []
    lyric_probe = None
    for song in candidates[:5]:
        try:
            result = module.get_lyrics(song, timeout=TIMEOUT, **kwargs)
            if lyric_probe is None:
                lyric_probe = song
            count = _lyrics_count(result)
            if count:
                lyric_success = (song, count)
                break
        except Exception as exc:
            lyric_errors.append("%s: %s" % (type(exc).__name__, exc))
    if not lyric_success and platform_id == "apple" and lyric_probe:
        raw, meta = apple.net.get_json_detailed(
            apple.THIRD_LYRIC_URL,
            params={"id": lyric_probe["id"], "ttml": "false"},
            headers={"User-Agent": apple.net.DEFAULT_UA},
            timeout=TIMEOUT,
            context={"operation": "SmokeLyrics", "platform": "apple"},
        )
        print("Apple 歌词接口诊断：%s；response_keys=%s；content_count=%s" % (
            meta,
            sorted(raw.keys()) if isinstance(raw, dict) else None,
            len(raw.get("content") or []) if isinstance(raw, dict)
            and isinstance(raw.get("content"), list) else None,
        ), flush=True)
    assert lyric_success, (
        "%s 歌词接口未取得非空歌词；尝试 %d 首；异常=%s" % (
            name, min(len(candidates), 5), "; ".join(lyric_errors[:3]) or "无"
        )
    )
    song, count = lyric_success
    print("歌词：成功，取得 %d 行；歌曲=%s / ID=%s" % (
        count, song.get("title") or "-", song["id"]
    ), flush=True)


def main():
    failures = []
    for platform_id, name, module, kwargs in PLATFORMS:
        try:
            _run_platform(platform_id, name, module, kwargs)
        except Exception as exc:
            failures.append((platform_id, str(exc)))
            print("FAILED：%s：%s" % (name, exc), flush=True)

    if failures:
        details = "\n".join(" - %s: %s" % item for item in failures)
        raise SystemExit(
            "\n%d/%d 个平台冒烟测试失败：\n%s" % (
                len(failures), len(PLATFORMS), details
            )
        )
    print("\n全部 %d 个已有平台的真实接口冒烟测试通过。" % len(PLATFORMS))


if __name__ == "__main__":
    main()
