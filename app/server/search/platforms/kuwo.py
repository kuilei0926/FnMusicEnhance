#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""酷我音乐搜索/封面/歌词，参考 Lyrico-Plugins/kuwo。"""
import base64
import re
import urllib.parse
import urllib.request
import zlib

from .. import net

SEARCH_URL = "https://search.kuwo.cn/r.s"
LYRIC_URL = "https://newlyric.kuwo.cn/newlyric.lrc"
MOBILE_LYRIC_URL = "https://m.kuwo.cn/newh5/singles/songinfoandlrc"
COVER_BASE = "https://img1.kuwo.cn/star/albumcover/"
KEY = b"yeelion"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.kuwo.cn/",
    "Accept": "application/json, text/plain, */*",
}
_TIME = re.compile(r"^\[(\d{2}):(\d{2})\.(\d{2,3})\](.*)$")
_WORD = re.compile(r"<(-?\d+),(-?\d+)>([^<]*)")


def _cover(path, size=800):
    path = str(path or "").strip()
    if not path:
        return ""
    parts = path.split("/")
    if parts[0].isdigit():
        parts[0] = str(size)
    else:
        parts.insert(0, str(size))
    return COVER_BASE + "/".join(parts)


def _map_song(item):
    artists = [x.strip() for x in str(item.get("ARTIST") or "").split("&") if x.strip()]
    rid = str(item.get("DC_TARGETID") or item.get("MUSICRID") or "")
    album = str(item.get("ALBUM") or "")
    title = str(item.get("SONGNAME") or item.get("NAME") or "")
    try:
        duration = int(float(item.get("DURATION") or 0) * 1000)
    except (ValueError, TypeError, OverflowError):
        duration = 0
    cover = _cover(item.get("web_albumpic_short"))
    fields = {"title": title, "artist": "/".join(artists), "album": album,
              "date": "", "cover_url": cover}
    if item.get("SUBTITLE"):
        fields["comment"] = str(item["SUBTITLE"])
    return {
        "id": rid, "title": title, "artist": "/".join(artists), "album": album,
        "duration": duration, "date": "", "trackNumber": "", "discNumber": "",
        "picUrl": cover, "fields": fields,
        "internal": {"kuwo_rid": str(item.get("DC_TARGETID") or ""),
                     "album_id": str(item.get("ALBUMID") or ""), "album": album},
    }


def _search(keyword, page, page_size, timeout):
    data = net.get_json(SEARCH_URL, params={
        "all": keyword, "ft": "music", "rformat": "json", "encoding": "utf8",
        "vipver": "MUSIC_9.4.0.0_W1", "pcjson": "1",
        "rn": min(max(int(page_size), 1), 50), "pn": max(int(page) - 1, 0),
    }, headers=HEADERS, timeout=timeout)
    items = data.get("abslist") if isinstance(data, dict) else None
    return items if isinstance(items, list) else []


def _album_info(album_id, album_name, timeout):
    if not album_name:
        return None
    data = net.get_json(SEARCH_URL, params={
        "all": album_name, "ft": "album", "rformat": "json", "encoding": "utf8",
        "pcjson": "1", "rn": 10, "pn": 0,
    }, headers=HEADERS, timeout=timeout)
    items = data.get("albumlist") if isinstance(data, dict) else None
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        if album_id and str(item.get("albumid") or item.get("id") or "") != album_id:
            continue
        return {"date": str(item.get("pub") or ""),
                "album_artist": str(item.get("artist") or item.get("aartist") or ""),
                "cover": str(item.get("hts_img") or item.get("img") or "")}
    return None


def search_songs(keyword, page=1, page_size=20, timeout=None):
    keyword = str(keyword or "").strip()
    if not keyword:
        return []
    result, seen = [], set()
    for item in _search(keyword, page, page_size, timeout):
        if not isinstance(item, dict):
            continue
        song = _map_song(item)
        if not song["id"] or not song["title"] or song["id"] in seen:
            continue
        seen.add(song["id"])
        result.append(song)
    # 专辑补全最多三次，避免封面候选搜索产生过多额外请求。
    budget = 3
    for song in result:
        if budget <= 0:
            break
        info = _album_info(song["internal"]["album_id"], song["album"], timeout)
        budget -= 1
        if not info:
            continue
        if info["date"]:
            song["date"] = song["fields"]["date"] = info["date"]
        if info["album_artist"]:
            song["fields"]["album_artist"] = info["album_artist"]
        if not song["picUrl"] and info["cover"]:
            song["picUrl"] = song["fields"]["cover_url"] = info["cover"]
    return result


def search_covers(keyword, search_type=0, page=1, page_size=5, timeout=None):
    return [s for s in search_songs(keyword, page, page_size, timeout)
            if s["picUrl"] and s["title"] and s["artist"] and s["album"] and s["date"]]


def _fetch_lyric(song_id, timeout):
    plain = ("user=12345,web,web,web&requester=localhost&req=1&rid=MUSIC_"
             + song_id + "&lrcx=1").encode("ascii")
    encrypted = bytes(value ^ KEY[i % len(KEY)] for i, value in enumerate(plain))
    url = LYRIC_URL + "?" + urllib.parse.quote(base64.b64encode(encrypted).decode(), safe="")
    req = urllib.request.Request(url, headers={**HEADERS, "Accept": "*/*",
                                                "Accept-Encoding": "gzip, deflate"})
    with urllib.request.urlopen(req, timeout=timeout or net.DEFAULT_TIMEOUT) as response:
        raw = response.read(net.MAX_BODY_BYTES + 1)
        encoding = (response.headers.get("Content-Encoding") or "").lower()
    if len(raw) > net.MAX_BODY_BYTES:
        raise ValueError("response too large")
    if encoding == "gzip":
        import gzip
        raw = gzip.decompress(raw)
    elif encoding == "deflate":
        try:
            raw = zlib.decompress(raw)
        except zlib.error:
            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
    if raw[:10].lower() != b"tp=content":
        return ""
    end = raw.find(b"\r\n\r\n")
    if end < 0:
        return ""
    compressed = raw[end + 4:]
    try:
        text = zlib.decompress(compressed).decode("ascii").strip()
    except (zlib.error, UnicodeDecodeError):
        try:
            text = zlib.decompress(compressed, -zlib.MAX_WBITS).decode("ascii").strip()
        except (zlib.error, UnicodeDecodeError):
            return ""
    try:
        payload = base64.b64decode(text)
    except (ValueError, TypeError):
        return ""
    decoded = bytes(value ^ KEY[i % len(KEY)] for i, value in enumerate(payload))
    return decoded.decode("gb18030", errors="replace")


def _parse_lyric(text):
    scale_match = re.search(r"\[kuwo:(\d+)\]", text or "")
    first, second = 1, 1
    if scale_match:
        try:
            value = int(scale_match.group(1), 8)
            first, second = value // 10, value % 10
            if not first or not second:
                first, second = 1, 1
        except ValueError:
            pass
    original, translations = [], []
    for line in str(text or "").splitlines():
        match = _TIME.match(line)
        if not match:
            continue
        fraction = match.group(3)
        start = int(match.group(1)) * 60000 + int(match.group(2)) * 1000
        start += int(fraction) * (10 if len(fraction) == 2 else 1)
        content = match.group(4) or ""
        plain = re.sub(r"<[^>]*>", "", content).strip()
        if not plain:
            continue
        if content.startswith("<0,0>") and re.search(r"[\u4e00-\u9fff]", content):
            translations.append((start, plain))
            continue
        words = []
        for word in _WORD.finditer(content):
            p1, p2, value = int(word.group(1)), int(word.group(2)), word.group(3)
            if value:
                ws = start + round(abs((p1 + p2) / (first * 2)))
                we = ws + round(abs((p1 - p2) / (second * 2)))
                words.append([ws, max(we, ws + 80), value])
        original.append((start, plain, words))
    original.sort(key=lambda x: x[0])
    lines, seen = [], set()
    for i, (start, plain, words) in enumerate(original):
        if (start, plain) in seen:
            continue
        seen.add((start, plain))
        nxt = original[i + 1][0] if i + 1 < len(original) else start + 4000
        end = words[-1][1] if words else (nxt - 10 if nxt > start + 200 else start + 2000)
        lines.append([start, max(end, start + 200), words or plain])
    translated = []
    for timestamp, value in translations:
        target = next((line for line in reversed(lines) if line[0] <= timestamp + 30), None)
        if target:
            if translated and translated[-1][0] == target[0]:
                translated[-1][2] = value
            else:
                translated.append([target[0], target[1], value])
    return {"original": lines, "translated": translated}


def _mobile_lyric(song_id, timeout):
    data = net.get_json(MOBILE_LYRIC_URL, params={"musicId": song_id},
                        headers=HEADERS, timeout=timeout)
    rows = ((data or {}).get("data") or {}).get("lrclist")
    parsed = []
    for item in rows if isinstance(rows, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            start = round(float(item.get("time")) * 1000)
        except (ValueError, TypeError, OverflowError):
            continue
        text = re.sub(r"<[^>]*>", "", str(item.get("lineLyric") or item.get("lyric") or "")).strip()
        if text:
            parsed.append((start, text))
    parsed.sort(key=lambda x: x[0])
    return {"original": [[start, parsed[i + 1][0] if i + 1 < len(parsed) else start + 4000, text]
                         for i, (start, text) in enumerate(parsed)]}


def get_lyrics(song, timeout=None):
    internal = song.get("internal") if isinstance(song.get("internal"), dict) else {}
    song_id = str(internal.get("kuwo_rid") or song.get("songId") or song.get("id") or "")
    song_id = re.sub(r"[^0-9]", "", song_id)
    if not song_id:
        return {"original": []}
    try:
        parsed = _parse_lyric(_fetch_lyric(song_id, timeout))
        if parsed["original"]:
            return parsed
    except Exception:
        pass
    try:
        return _mobile_lyric(song_id, timeout)
    except Exception:
        return {"original": []}
