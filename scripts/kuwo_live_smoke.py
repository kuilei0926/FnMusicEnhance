#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""针对酷我线上服务的真实接口冒烟测试，在 GitHub Actions runner 中执行。"""
import json
import sys
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.server.search.platforms import kuwo

BASE = "https://search.kuwo.cn/r.s"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
    "Referer": "https://www.kuwo.cn/",
    "Accept": "application/json, text/plain, */*",
}


def get_json(params):
    url = BASE + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=25) as response:
        assert response.status == 200, f"HTTP {response.status}: {url}"
        raw = response.read(4 * 1024 * 1024)
    return json.loads(raw.decode("utf-8"))


def lyric_count(parsed):
    lines = parsed.get("original") if isinstance(parsed, dict) else None
    return len(lines) if isinstance(lines, list) else 0


def main():
    songs = get_json({
        "all": "周杰伦", "ft": "music", "rformat": "json",
        "encoding": "utf8", "vipver": "MUSIC_9.4.0.0_W1",
        "pcjson": "1", "rn": "10", "pn": "0",
    })
    items = songs.get("abslist") if isinstance(songs, dict) else None
    assert isinstance(items, list) and items, f"歌曲搜索无结果：{str(songs)[:500]}"

    candidates = []
    seen = set()
    for item in items:
        song = kuwo._map_song(item)
        if song["id"] and song["id"] not in seen:
            seen.add(song["id"])
            candidates.append(song)
    assert candidates, "歌曲搜索结果没有可用歌曲 ID"
    song = candidates[0]
    print(f"歌曲搜索：HTTP 200，返回 {len(items)} 条；样例 {song['title']} / ID={song['id']}")

    album_name = song["album"]
    album_id = song["internal"].get("album_id", "")
    if album_name:
        album = get_json({
            "all": album_name, "ft": "album", "rformat": "json",
            "encoding": "utf8", "pcjson": "1", "rn": "5", "pn": "0",
        })
        album_items = album.get("albumlist") if isinstance(album, dict) else None
        assert isinstance(album_items, list), f"专辑搜索响应结构异常：{str(album)[:500]}"
        matched = [x for x in album_items if not album_id or
                   str(x.get("albumid") or x.get("id") or "") == album_id]
        print(f"专辑搜索：HTTP 200，返回 {len(album_items)} 条；匹配专辑 {len(matched)} 条")

    cover_url = song["picUrl"]
    assert cover_url, "歌曲搜索结果没有封面地址"
    request = urllib.request.Request(cover_url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=25) as response:
        data = response.read(64)
        content_type = response.headers.get("Content-Type", "")
        assert response.status == 200 and data, f"封面请求异常：HTTP {response.status}"
        assert content_type.lower().startswith("image/"), f"封面响应不是图片：{content_type}"
        print(f"封面：HTTP {response.status}，Content-Type={content_type}")

    encrypted_ok = None
    mobile_ok = None
    failures = []
    for candidate in candidates:
        music_id = candidate["internal"].get("kuwo_rid") or candidate["id"]
        music_id = "".join(ch for ch in str(music_id) if ch.isdigit())
        if not music_id:
            continue

        if encrypted_ok is None:
            try:
                raw_lyric = kuwo._fetch_lyric(music_id, 25)
                parsed = kuwo._parse_lyric(raw_lyric)
                count = lyric_count(parsed)
                if count:
                    encrypted_ok = (candidate["title"], music_id, count)
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                failures.append(f"加密歌词 ID={music_id}: {type(exc).__name__}: {exc}")

        if mobile_ok is None:
            try:
                parsed = kuwo._mobile_lyric(music_id, 25)
                count = lyric_count(parsed)
                if count:
                    mobile_ok = (candidate["title"], music_id, count)
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                failures.append(f"移动端歌词 ID={music_id}: {type(exc).__name__}: {exc}")

        if encrypted_ok and mobile_ok:
            break

    if encrypted_ok:
        print(f"加密逐字歌词：取得 {encrypted_ok[2]} 行；歌曲={encrypted_ok[0]} / ID={encrypted_ok[1]}")
    else:
        print("加密逐字歌词：未取得可解析的非空歌词")
    if mobile_ok:
        print(f"移动端逐行歌词：取得 {mobile_ok[2]} 行；歌曲={mobile_ok[0]} / ID={mobile_ok[1]}")
    else:
        print("移动端逐行歌词：未取得可解析的非空歌词")

    if failures:
        for failure in failures:
            print(f"歌词请求异常：{failure}")

    assert encrypted_ok, "加密逐字歌词接口未能返回可解析的非空歌词"
    assert mobile_ok, "移动端歌词接口未能返回可解析的非空歌词"


if __name__ == "__main__":
    main()
