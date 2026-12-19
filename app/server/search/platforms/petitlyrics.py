#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PetitLyrics 搜索和加密歌词解析，按官方插件的 WSY/LSY/plain 优先级获取。"""
import base64
import re
import xml.etree.ElementTree as ET

from .. import net
from ._lyrics_common import make_lyrics, map_song

API_URL = "https://p0.petitlyrics.com/api/GetPetitLyricsData.php"
HEADERS = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/x-www-form-urlencoded"}


def _request(title, artist="", album="", lyric_type=3, timeout=None):
    return net.post_form(API_URL, {
        "clientAppId": "p1110417", "terminalType": "10",
        "lyricsType": str(lyric_type), "key_title": title,
        "key_artist": artist, "key_album": album,
    }, headers=HEADERS, timeout=timeout)


def _parse_response(xml_text):
    try:
        root = ET.fromstring(xml_text or "")
    except ET.ParseError:
        return []
    status = next((x.text or "" for x in root.iter() if x.tag.rsplit("}", 1)[-1] == "status"), "")
    if status.strip() != "00000000":
        return []
    songs = []
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1] != "song":
            continue
        item = {child.tag.rsplit("}", 1)[-1]: (child.text or "").strip() for child in node}
        if item.get("lyricsData"):
            songs.append(item)
    return songs


def _decode_wsy(raw):
    try:
        root = ET.fromstring(raw.decode("utf-8-sig"))
    except (ET.ParseError, UnicodeDecodeError):
        return []
    rows = []
    for line in root.iter():
        if line.tag.rsplit("}", 1)[-1].lower() != "line":
            continue
        words = []
        for word in list(line):
            if word.tag.rsplit("}", 1)[-1].lower() != "word":
                continue
            values = {x.tag.rsplit("}", 1)[-1].lower(): (x.text or "") for x in word}
            body = values.get("wordstring", "").strip()
            if not body:
                continue
            start = int(values.get("starttime") or 0)
            end = int(values.get("endtime") or start + 1)
            words.append([start, max(start + 1, end), body])
        if words:
            rows.append([words[0][0], words[-1][1], words])
    return rows


def _decode_lsy_timings(raw):
    if len(raw) < 0xCC:
        return []
    line_count = int.from_bytes(raw[0x38:0x3C], "little")
    if line_count <= 0 or line_count > 10000 or len(raw) < 0xCC + 2 * line_count:
        return []
    switch = raw[0x19] != 0
    key = int.from_bytes(raw[0x1A:0x1C], "little")
    if switch:
        key = ((key & 0x0003) | ((key & 0x000C) << 2) | ((key & 0x0030) >> 2)
               | ((key & 0x00C0) << 2) | ((key & 0x0300) >> 2)
               | ((key & 0x0C00) << 2) | ((key & 0x3000) >> 2) | (key & 0xC000))
    values, wraps, previous = [], 0, 0
    for i in range(line_count):
        current = int.from_bytes(raw[0xCC + 2*i:0xCE + 2*i], "little") ^ key
        if i and current < previous:
            wraps += 1
        previous = current
        values.append((current + wraps * 65536) * 10)
    return values


def _plain_lines(text):
    rows = []
    for index, line in enumerate(re.sub(r"\r\n?", "\n", text).split("\n")):
        line = line.strip()
        if line:
            rows.append([index * 3000, (index + 1) * 3000, line])
    return rows


def search_songs(*args, **kwargs):
    return []


def search_covers(*args, **kwargs):
    return []


def get_lyrics(song, timeout=None):
    request = song if isinstance(song, dict) and "song" in song else {}
    song = request.get("song") or song
    if not isinstance(song, dict) or not song.get("title"):
        return {"original": []}
    title, artist, album = song.get("title", ""), song.get("artist", ""), song.get("album", "")
    word_rows = []
    lsy_times = []
    plain_text = ""
    for lyric_type in (3, 2, 1):
        try:
            items = _parse_response(_request(title, artist, album, lyric_type, timeout))
        except Exception:
            items = []
        for item in items:
            try:
                raw = base64.b64decode(item["lyricsData"])
            except Exception:
                continue
            if lyric_type == 3 and not word_rows and raw.lstrip().startswith(b"<"):
                word_rows = _decode_wsy(raw)
            elif lyric_type == 2 and not lsy_times:
                lsy_times = _decode_lsy_timings(raw)
            elif lyric_type == 1 and not plain_text:
                plain_text = raw.decode("utf-8-sig", errors="replace").strip()
        if word_rows:
            break
    if word_rows:
        return {"type": "structured", "tags": {"ti": title, "ar": artist, "al": album or title,
                "date": str(song.get("date") or "0000")}, "original": word_rows}
    if plain_text:
        lrc = make_lyrics(song, plain_text)
        if lrc and lrc.get("original"):
            return lrc
        rows = _plain_lines(plain_text)
        if lsy_times and len(lsy_times) == len(rows):
            for i, row in enumerate(rows):
                row[0] = lsy_times[i]
                row[1] = lsy_times[i + 1] if i + 1 < len(rows) else row[0] + 3000
        return {"type": "structured", "tags": {"ti": title, "ar": artist, "al": album or title,
                "date": str(song.get("date") or "0000")}, "original": rows}
    return {"original": []}
