#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
汽水音乐（抖音）搜索/封面/歌词（移植自 Lyrico Lyrico-Plugins/soda/source.js
与 musicdl modules/sources/soda.py）。

- 歌曲搜索：GET https://api.qishui.com/luna/search/track（汽水客户端参数与登录态）
- 歌手/专辑封面搜索：GET /luna/pc/search/artist 或 /luna/pc/search/album
- 歌词：track_v2 接口（逐词内容 → 行级 LRC，含中文译文）
- 封面：album.url_cover（urls[0] + uri + '~c5_xxx.jpg'）
"""

import json
import os
import re
import secrets
import time
import uuid

from .. import net

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
}

SEARCH_URL = "https://api.qishui.com/luna/search/track"
TRACK_URL = "https://api.qishui.com/luna/pc/track_v2"
SEARCH_HEADERS = {
    "User-Agent": "LunaPC/3.4.0(388267242)",
    "Content-Type": "application/json; charset=utf-8",
    "X-Luna-Background-Type": "foreground",
    "X-Luna-Is-Background-Req": "0",
    "X-Luna-Is-Local-User": "1",
    "Accept-Encoding": "gzip, deflate",
}
_SEARCH_PARAMS = {
    "device_platform": "android",
    "os": "android",
    "ssmix": "a",
    "cdid": str(uuid.uuid4()),
    "channel": "xiaomi_8478_64",
    "aid": "386088",
    "app_name": "luna",
    "version_code": "100198030",
    "version_name": "19.8.0",
    "manifest_version_code": "100198030",
    "update_version_code": "100198030",
    "resolution": "1080*1920",
    "dpi": "480",
    "device_type": "ABR-AL80",
    "device_brand": "HUAWEI",
    "language": "zh",
    "os_api": "35",
    "os_version": "15",
    "ac": "wifi",
    "device_model": "ABR-AL80",
    "save_power": "0",
    "font_size": "1.00",
    "luna_first_launch_apk_type": "normal_apk",
    "diversion_channel_name": "xiaomi_8478_64",
    "is_car_play": "0",
    "battery": "0.99",
    "network_speed": "10156",
    "hybrid_version_code": "100198030",
    "tz_name": "Asia/Shanghai",
    "tz_offset": "28800",
    "luna_register_time": str(int(time.time()) - 60 * 60 * 24 * 60),
    "diversion_category_level_two": "Xiaomi商店-自然",
    "package": "com.luna.music",
    "charge": "0",
    "luna_apk_type": "normal_apk",
    "output_device_type": "Phone",
    "volume": "1.00",
    "brightness": "0.08",
    "need_personal_recommend": "1",
    "is_teen_mode": "0",
    "sim_region": "cn",
    "diversion_category_level_one": "厂商商店-自然",
    "android_device_type": "default",
    "iid": str(10**15 + secrets.randbelow(9 * 10**15)),
    "device_id": str(10**15 + secrets.randbelow(9 * 10**15)),
}

# PC/web 参数集用于歌词与歌手、专辑搜索。
_BASE_PARAMS = {
    "aid": "386088",
    "device_platform": "web",
    "channel": "pc_web",
}


class SearchItems(list):
    def __init__(self, items=(), diagnostic=None):
        super().__init__(items)
        self.diagnostic = diagnostic or {}


def _search_headers():
    headers = dict(SEARCH_HEADERS)
    cookie = os.environ.get("SODA_COOKIE", "").strip()
    if cookie:
        headers["Cookie"] = cookie
    for variable, header in (("SODA_X_HELIOS", "X-Helios"),
                             ("SODA_X_MEDUSA", "X-Medusa")):
        value = os.environ.get(variable, "").strip()
        if value:
            headers[header] = value
    return headers

_LINE_RE = re.compile(r"\[(\d+),(\d+)\]")
_WORD_RE = re.compile(r"<(\d+),(\d+),\d+>([^<]*)")
_BODY_TAG_RE = re.compile(r"<[^>]*>")
_UNESCAPE_RE = re.compile(r"\\u003[CE]")  # 汽水返回 </> 反转义


def _unescape(text):
    return _UNESCAPE_RE.sub(
        lambda m: "<" if m.group(0).endswith("C") else ">", text
    )


def _track_from_item(item):
    """从 result_groups[0].data[] 的一项提取 entity.track。"""
    if not isinstance(item, dict):
        return None
    entity = item.get("entity")
    if not isinstance(entity, dict):
        return None
    track = entity.get("track")
    return track if isinstance(track, dict) else None


def _build_cover(cover, size=500):
    """album.url_cover / album.cover → 指定尺寸的完整图片 URL。"""
    if not isinstance(cover, dict):
        return ""
    urls = cover.get("urls")
    uri = cover.get("uri") or ""
    domain = urls[0] if isinstance(urls, list) and urls else ""
    if not domain or not uri:
        return ""
    if uri in domain:
        resized = re.sub(r"~c5_\d+x\d+\.jpg(?:$)", "~c5_%dx%d.jpg" % (size, size), domain)
        return resized if resized != domain else domain + "~c5_%dx%d.jpg" % (size, size)
    return domain + uri + "~c5_%dx%d.jpg" % (size, size)


def _map_track(track):
    artists = [
        str(a.get("name"))
        for a in (track.get("artists") or [])
        if isinstance(a, dict) and a.get("name")
    ]
    album = track.get("album") if isinstance(track.get("album"), dict) else {}
    cover = album.get("url_cover") or album.get("cover")
    date = (
        track.get("publish_time")
        or track.get("publishTime")
        or album.get("release_date")
        or album.get("releaseDate")
        or ""
    )
    return {
        "id": str(track.get("id") or ""),
        "title": str(track.get("name") or ""),
        "artist": "/".join(artists),
        "album": str(album.get("name") or ""),
        "duration": int(track.get("duration") or 0),
        "date": str(date or ""),
        "trackNumber": "",
        "discNumber": "",
        "picUrl": _build_cover(cover, 500),
        "fields": {},
        "internal": {"soda_id": str(track.get("id") or "")},
    }


def _search_raw(keyword, api, page, page_size, timeout):
    params = dict(_BASE_PARAMS)
    params.update({"q": keyword, "cursor": (page - 1) * page_size,
                   "search_method": "input"})
    data = net.get_json(api, params=params, headers=HEADERS, timeout=timeout)
    if not isinstance(data, dict):
        return None
    groups = data.get("result_groups")
    if not isinstance(groups, list) or not groups:
        return None
    group = groups[0]
    return group.get("data") if isinstance(group, dict) else None


def search_songs(keyword, page=1, page_size=20, timeout=None):
    params = dict(_SEARCH_PARAMS)
    params.update({
        "_rticket": str(int(time.time() * 1000)),
        "q": keyword,
        "cursor": (page - 1) * page_size,
        "count": page_size,
    })
    data, meta = net.get_json_detailed(
        SEARCH_URL, params=params, headers=_search_headers(), timeout=timeout,
        context={"keyword": keyword},
    )
    diagnostic = {
        "source": "soda",
        "httpStatus": meta.get("httpStatus"),
        "elapsedMs": meta.get("elapsedMs"),
    }
    if not meta.get("ok"):
        error_type = meta.get("errorType") or "NETWORK_ERROR"
        if error_type == "PARSE_ERROR" and not meta.get("bytes"):
            reason = (
                "汽水音乐搜索接口返回空响应；请检查 SODA_COOKIE、配套鉴权请求头及网络访问"
            )
        elif error_type == "PARSE_ERROR":
            reason = "汽水音乐返回无效 JSON"
        else:
            reason = meta.get("reason") or "汽水音乐请求失败"
        diagnostic.update({
            "status": "SOURCE_ERROR",
            "errorType": error_type,
            "reason": reason,
        })
        return SearchItems([], diagnostic)
    if not isinstance(data, dict):
        diagnostic.update({
            "status": "SOURCE_ERROR",
            "errorType": "INVALID_RESPONSE",
            "reason": "汽水音乐搜索响应格式无效",
        })
        return SearchItems([], diagnostic)
    status_info = data.get("status_info")
    if not isinstance(status_info, dict):
        status_info = {}
    api_status = data.get("status_code") or status_info.get("status_code") or 0
    try:
        api_status = int(api_status)
    except (TypeError, ValueError):
        api_status = -1
    if api_status != 0:
        diagnostic.update({
            "status": "SOURCE_ERROR",
            "errorType": "API_ERROR",
            "reason": str(status_info.get("status_msg") or api_status),
        })
        return SearchItems([], diagnostic)
    groups = data.get("result_groups")
    if not isinstance(groups, list):
        diagnostic.update({
            "status": "SOURCE_ERROR",
            "errorType": "INVALID_RESPONSE",
            "reason": "汽水音乐搜索响应缺少 result_groups",
        })
        return SearchItems([], diagnostic)
    seen = set()
    out = []
    for group in groups:
        items = group.get("data") if isinstance(group, dict) else None
        if not isinstance(items, list):
            continue
        for item in items:
            track = _track_from_item(item)
            track_id = str(track.get("id") or "") if track else ""
            if not track_id or track_id in seen:
                continue
            seen.add(track_id)
            out.append(_map_track(track))
    diagnostic.update({
        "status": "MATCHED" if out else "NO_RESULT",
        "itemCount": len(out),
    })
    return SearchItems(out, diagnostic)


def search_covers(keyword, search_type=0, page=1, page_size=5, timeout=None):
    """封面搜索（0=歌曲 1=歌手 2=专辑）。"""
    if search_type == 1:
        items = _search_raw(keyword, "https://api.qishui.com/luna/pc/search/artist",
                            page, page_size, timeout)
        if not isinstance(items, list):
            return []
        out = []
        for item in items:
            if not isinstance(item, dict):
                continue
            entity = item.get("entity") if isinstance(item.get("entity"), dict) else {}
            artist = entity.get("artist") if isinstance(entity.get("artist"), dict) else {}
            avatar = artist.get("url_avatar")
            pic = ""
            if isinstance(avatar, dict):
                urls = avatar.get("urls")
                uri = avatar.get("uri") or ""
                domain = urls[0] if isinstance(urls, list) and urls else ""
                if domain and uri:
                    if uri in domain:
                        resized = re.sub(r"~c5_\d+x\d+\.jpg(?:$)", "~c5_800x800.jpg", domain)
                        pic = resized if resized != domain else domain + "~c5_800x800.jpg"
                    else:
                        pic = domain + uri + "~c5_800x800.jpg"
            name = str(artist.get("name") or "")
            out.append({
                "id": str(artist.get("id") or ""),
                "title": name,
                "artist": name,
                "album": "",
                "duration": 0,
                "date": "",
                "trackNumber": "",
                "discNumber": "",
                "picUrl": pic,
                "fields": {},
                "internal": {},
            })
        return out
    if search_type == 2:
        items = _search_raw(keyword, "https://api.qishui.com/luna/pc/search/album",
                            page, page_size, timeout)
        if not isinstance(items, list):
            return []
        out = []
        for item in items:
            if not isinstance(item, dict):
                continue
            entity = item.get("entity") if isinstance(item.get("entity"), dict) else {}
            album = entity.get("album") if isinstance(entity.get("album"), dict) else {}
            out.append({
                "id": str(album.get("id") or ""),
                "title": str(album.get("name") or ""),
                "artist": "",
                "album": str(album.get("name") or ""),
                "duration": 0,
                "date": "",
                "trackNumber": "",
                "discNumber": "",
                "picUrl": _build_cover(album.get("url_cover") or album.get("cover"), 800),
                "fields": {},
                "internal": {},
            })
        return out
    return [s for s in search_songs(keyword, page, page_size, timeout) if s["picUrl"]]


def _timed_to_structured(content):
    """汽水逐词格式 `[start,dur]<off,dur,flag>text...` → structured 行数组。

    词绝对开始 = lineStart + offset；词结束 = wordStart + duration（dur=0 兜底 +300）。
    无词标签时剥离标签取整行文本。
    """
    if not content:
        return []
    lines = []
    for raw_line in content.split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        m = _LINE_RE.match(line)
        if not m:
            continue
        start = int(m.group(1))
        dur = int(m.group(2))
        end = start + dur if dur else start + 2000
        body = line[m.end():]
        words = _WORD_RE.findall(body)
        if words:
            word_list = []
            for off, wd, text in words:
                ws = start + int(off)
                we = ws + int(wd) if int(wd) else ws + 300
                if text:
                    word_list.append([ws, we, text])
            if not word_list:
                continue
            payload = word_list
        else:
            text = _BODY_TAG_RE.sub("", body).strip()
            if not text:
                continue
            payload = text
        lines.append([start, end, payload])
    return lines


def get_lyrics(song, timeout=None):
    """获取歌词。song: dict（含 songId/id）。track_v2 接口，返回 structured 行/词 + 译文。"""
    song_id = str(song.get("songId") or song.get("id") or "")
    if not song_id:
        return {"original": []}
    data = net.get_json(
        TRACK_URL,
        params={
            "track_id": song_id,
            "media_type": "track",
            **_BASE_PARAMS,
        },
        headers=HEADERS,
        timeout=timeout,
    )
    if not isinstance(data, dict):
        return {"original": []}
    lyric = data.get("lyric")
    if not isinstance(lyric, dict):
        return {"original": []}
    content = _unescape(lyric.get("content") or "")
    translations = lyric.get("translations") or {}
    translated = []
    if isinstance(translations, dict):
        cn = translations.get("cn")
        if isinstance(cn, dict):
            translated = _timed_to_structured(_unescape(cn.get("content") or ""))
    return {
        "original": _timed_to_structured(content),
        "translated": translated,
    }
