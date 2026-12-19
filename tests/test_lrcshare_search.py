#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import unittest
from unittest.mock import patch

from app.server.search.platforms import lrcshare
from app.server.search.sources import SOURCE_REGISTRY


class LrcShareTests(unittest.TestCase):
    def setUp(self):
        lrcshare._cached_session = ""
        lrcshare._cached_session_expiry = 0
        lrcshare._cached_catalog = None
        lrcshare._cached_catalog_expiry = 0

    def test_registered(self):
        self.assertIs(SOURCE_REGISTRY["lrcshare"]["impl"], lrcshare)
        self.assertEqual(SOURCE_REGISTRY["lrcshare"]["name"], "LrcShare")
        self.assertEqual(
            SOURCE_REGISTRY["lrcshare"]["capabilities"],
            ["searchSongs", "searchCovers", "getLyrics"],
        )

    def test_map_song(self):
        song = lrcshare._map_song({
            "id": 123,
            "title": "测试歌曲",
            "artists": [{"name": "歌手甲"}, {"name": "歌手乙"}],
            "album": {
                "name": "测试专辑",
                "year": 2024,
                "cover": "https://img.example/cover.jpg",
                "artists": [{"name": "专辑艺人"}],
            },
            "duration": 215000,
            "genres": ["流行", "摇滚"],
        })
        self.assertEqual(song["id"], "123")
        self.assertEqual(song["artist"], "歌手甲/歌手乙")
        self.assertEqual(song["album"], "测试专辑")
        self.assertEqual(song["duration"], 215000)
        self.assertEqual(song["picUrl"], "https://img.example/cover.jpg")
        self.assertEqual(song["fields"]["album_artist"], "专辑艺人")
        self.assertEqual(song["fields"]["genre"], "流行/摇滚")

    @patch.object(lrcshare, "_catalog_allows", return_value=True)
    @patch.object(lrcshare, "_search_raw")
    @patch.object(lrcshare, "_enrich_song")
    def test_search_maps_items_and_enriches(self, enrich, search, _catalog):
        search.return_value = [{
            "id": "song-1", "title": "晴天",
            "artists": [{"name": "周杰伦"}],
            "album": {"name": "叶惠美", "year": 2003, "cover": "https://img/1.jpg"},
            "duration": 269000,
        }]
        songs = lrcshare.search_songs("晴天", timeout=5)
        self.assertEqual(songs[0]["id"], "song-1")
        self.assertEqual(songs[0]["title"], "晴天")
        enrich.assert_called_once()

    @patch.object(lrcshare, "search_songs")
    def test_search_covers_only_returns_songs_with_cover(self, search):
        search.return_value = [
            {"id": "1", "picUrl": "https://img/1.jpg"},
            {"id": "2", "picUrl": ""},
        ]
        self.assertEqual(
            [item["id"] for item in lrcshare.search_covers("晴天")], ["1"]
        )
        self.assertFalse(search.call_args.kwargs["enrich"])

    @patch.object(lrcshare, "_detail")
    def test_get_lyrics_prefers_multilingual_versions(self, detail):
        song = {
            "id": "1",
            "title": "晴天",
            "artist": "周杰伦",
            "album": "叶惠美",
            "fields": {},
            "internal": {
                "lyric_lines": {
                    "versions": [
                        {
                            "kind": "original",
                            "lang": "zh",
                            "rows": [
                                {"time_ms": 1000, "end_ms": 2200,
                                 "text": "<0:500>天空<500:700>好想雨"},
                            ],
                        },
                        {
                            "kind": "translation",
                            "lang": "en",
                            "rows": [
                                {"time_ms": 1000, "end_ms": 2200,
                                 "text": "The sky"},
                            ],
                        },
                        {
                            "kind": "romanization",
                            "lang": "zh-Latn",
                            "rows": [
                                {"time_ms": 1000, "end_ms": 2200,
                                 "text": "tian kong"},
                            ],
                        },
                    ]
                }
            },
        }
        result = lrcshare.get_lyrics(song)
        detail.assert_not_called()
        self.assertEqual(result["original"][0][0:2], [1000, 2200])
        self.assertEqual(result["original"][0][2][0], [1000, 1500, "天空"])
        self.assertEqual(result["translated"][0][2], "The sky")
        self.assertEqual(result["romanization"][0][2], "tian kong")

    @patch.object(lrcshare, "_detail", return_value={"lrc": "[00:01.00]回退歌词"})
    def test_get_lyrics_falls_back_to_lrc(self, _detail):
        result = lrcshare.get_lyrics({"id": "legacy", "fields": {}})
        self.assertEqual(result["original"][0][0], 1000)
        self.assertEqual(result["original"][0][2], "回退歌词")

    @patch.object(lrcshare.net, "get_json")
    def test_request_fetches_and_reuses_session(self, get_json):
        get_json.side_effect = [
            {"code": 200, "data": {"session_token": "session-1"}},
            {"code": 200, "data": {"items": []}},
            {"code": 200, "data": {"items": []}},
        ]
        lrcshare._request("/search", {"keyword": "晴天"}, timeout=5)
        lrcshare._request("/search", {"keyword": "青花瓷"}, timeout=5)
        self.assertEqual(get_json.call_count, 3)
        first_search_headers = get_json.call_args_list[1].kwargs["headers"]
        second_search_headers = get_json.call_args_list[2].kwargs["headers"]
        self.assertEqual(first_search_headers["X-LrcShare-Session"], "session-1")
        self.assertEqual(second_search_headers["X-LrcShare-Session"], "session-1")


if __name__ == "__main__":
    unittest.main()
