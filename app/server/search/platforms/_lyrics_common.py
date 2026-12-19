#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""歌词平台共用的匹配、LRC 与 TTML 解析工具。"""
import difflib
import re
import xml.etree.ElementTree as ET

from ..lyric_tools import lrc_to_structured


def text(value):
    return str(value or "").strip()


def map_song(song_id, title, artist="", album="", duration=0, date="", cover="",
             internal=None, separator="/"):
    artists = artist if isinstance(artist, str) else separator.join(
        text(x) for x in (artist or []) if text(x)
    )
    fields = {"title": text(title), "artist": artists, "album": text(album),
              "date": text(date)}
    if cover:
        fields["cover_url"] = cover
    return {"id": text(song_id), "title": text(title), "artist": artists,
            "album": text(album), "duration": int(duration or 0), "date": text(date),
            "picUrl": text(cover), "fields": fields, "internal": dict(internal or {})}


def best_match(song, items, title_key, artist_key, duration_key=None, scale=1000):
    target_title = text(song.get("title")).casefold()
    target_artist = text(song.get("artist")).casefold()
    best, best_score = None, -1
    for item in items or []:
        title = text(item.get(title_key)).casefold()
        artist = text(item.get(artist_key)).casefold()
        score = difflib.SequenceMatcher(None, target_title, title).ratio() * 60
        score += difflib.SequenceMatcher(None, target_artist, artist).ratio() * 35
        if duration_key:
            try:
                diff = abs(int(song.get("duration") or 0) - int(float(item.get(duration_key) or 0) * scale))
                score += max(0, 5 - diff / 30000)
            except (TypeError, ValueError, OverflowError):
                pass
        if score > best_score:
            best, best_score = item, score
    return best


def parse_time(value):
    value = text(value)
    if not value:
        return 0
    try:
        if value.endswith("ms"):
            return int(float(value[:-2]))
        if value.endswith("s"):
            return int(float(value[:-1]) * 1000)
        parts = value.split(":")
        if len(parts) == 3:
            return int((float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])) * 1000)
        if len(parts) == 2:
            return int((float(parts[0]) * 60 + float(parts[1])) * 1000)
        return int(float(value))
    except (ValueError, TypeError, OverflowError):
        return 0


def ttml_to_structured(ttml):
    """将 TTML/Timed Text 的 p/span 时间轴转换为宿主 structured 行格式。"""
    try:
        root = ET.fromstring(str(ttml or ""))
    except (ET.ParseError, ValueError, TypeError):
        return []
    rows = []
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1].lower() != "p":
            continue
        begin = parse_time(node.attrib.get("begin") or node.attrib.get("start"))
        end = parse_time(node.attrib.get("end"))
        if not end:
            end = begin + parse_time(node.attrib.get("dur")) or begin + 3000
        words = []
        cursor = begin
        for child in list(node):
            if child.tag.rsplit("}", 1)[-1].lower() not in ("span", "br"):
                continue
            body = "".join(child.itertext()).strip()
            if not body:
                continue
            start = parse_time(child.attrib.get("begin")) or cursor
            finish = parse_time(child.attrib.get("end"))
            if not finish:
                finish = start + parse_time(child.attrib.get("dur"))
            if finish <= start:
                finish = max(start + 1, end)
            words.append([start, finish, body])
            cursor = finish
        body_text = "".join(node.itertext()).strip()
        if not body_text:
            continue
        rows.append([begin, max(end, begin + 1), words if words else body_text])
    rows.sort(key=lambda row: row[0])
    for index, row in enumerate(rows):
        if row[1] <= row[0]:
            row[1] = rows[index + 1][0] if index + 1 < len(rows) else row[0] + 3000
    return rows


def parse_lyrics(value, word_tags=False):
    value = text(value)
    if not value:
        return []
    if value.lstrip().startswith("<"):
        parsed = ttml_to_structured(value)
        if parsed:
            return parsed
    if word_tags:
        rows = []
        for line in value.splitlines():
            matches = list(re.finditer(r"<(\d{1,7})(?::(\d{1,7}))?>", line))
            if not matches:
                continue
            words = []
            for i, match in enumerate(matches):
                start = int(match.group(1))
                end = start + int(match.group(2) or 0)
                next_start = int(matches[i + 1].group(1)) if i + 1 < len(matches) else start + 3000
                body = line[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(line)]
                if body:
                    words.append([start, max(end, next_start if not end else end), body])
            if words:
                rows.append([words[0][0], words[-1][1], words])
        if rows:
            return rows
    return lrc_to_structured(value)


def make_lyrics(song, value, word_tags=False, plain=False):
    original = parse_lyrics(value, word_tags=word_tags)
    if not original:
        return None
    return {"type": "structured", "tags": {
        "ti": text(song.get("title")) or "Unknown",
        "ar": text(song.get("artist")) or "Unknown Artist",
        "al": text(song.get("album")) or text(song.get("title")) or "Unknown",
        "date": text(song.get("date")) or "0000",
    }, "original": original}
