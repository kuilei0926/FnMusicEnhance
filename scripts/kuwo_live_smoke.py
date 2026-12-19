#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""针对酷我线上服务的临时冒烟测试，在 GitHub Actions runner 中执行。"""
import json
import urllib.parse
import urllib.request

BASE = "https://search.kuwo.cn/r.s"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
    "Referer": "https://www.kuwo.cn/",
}


def get_json(params):
    url = BASE + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=20) as response:
        assert response.status == 200, f"HTTP {response.status}: {url}"
        raw = response.read(4 * 1024 * 1024)
    return json.loads(raw.decode("utf-8"))


def main():
    songs = get_json({
        "all": "周杰伦", "ft": "music", "rformat": "json",
        "encoding": "utf8", "vipver": "MUSIC_9.4.0.0_W1",
        "pcjson": "1", "rn": "5", "pn": "0",
    })
    items = songs.get("abslist") if isinstance(songs, dict) else None
    assert isinstance(items, list) and items, f"歌曲搜索无结果：{str(songs)[:500]}"
    song = items[0]
    rid = str(song.get("DC_TARGETID") or song.get("MUSICRID") or "")
    assert rid, f"搜索结果缺少歌曲 ID：{song}"
    print(f"歌曲搜索：HTTP 200，返回 {len(items)} 条；样例 {song.get('SONGNAME')} / ID={rid}")

    album_name = str(song.get("ALBUM") or "")
    album_id = str(song.get("ALBUMID") or "")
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

    cover_path = str(song.get("web_albumpic_short") or "")
    if cover_path:
        parts = cover_path.split("/")
        if parts[0].isdigit():
            parts[0] = "800"
        else:
            parts.insert(0, "800")
        cover_url = "https://img1.kuwo.cn/star/albumcover/" + "/".join(parts)
        request = urllib.request.Request(cover_url, headers=HEADERS)
        with urllib.request.urlopen(request, timeout=20) as response:
            data = response.read(64)
            assert response.status == 200 and data, f"封面请求异常：HTTP {response.status}"
            print(f"封面：HTTP {response.status}，Content-Type={response.headers.get('Content-Type')}")

    lyric_url = "https://m.kuwo.cn/newh5/singles/songinfoandlrc?" + urllib.parse.urlencode({"musicId": rid})
    request = urllib.request.Request(lyric_url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read(4 * 1024 * 1024).decode("utf-8"))
        assert response.status == 200 and isinstance(payload, dict), "移动端歌词响应结构异常"
        data = payload.get("data") or {}
        rows = data.get("lrclist") if isinstance(data, dict) else None
        print(f"移动端歌词：HTTP {response.status}，lrclist={len(rows) if isinstance(rows, list) else '无'}")


if __name__ == "__main__":
    main()
