#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import unittest
from unittest.mock import patch

from app.server.search.platforms import kuwo
from app.server.search.sources import SOURCE_REGISTRY


class KuwoTests(unittest.TestCase):
    def test_registered(self):
        self.assertIs(SOURCE_REGISTRY["kuwo"]["impl"], kuwo)
        self.assertEqual(SOURCE_REGISTRY["kuwo"]["name"], "酷我音乐")

    def test_song_mapping(self):
        song = kuwo._map_song({
            "DC_TARGETID": "123", "SONGNAME": "测试", "ARTIST": "甲&乙",
            "ALBUM": "专辑", "DURATION": "180",
            "web_albumpic_short": "120/a/b.jpg",
        })
        self.assertEqual(song["artist"], "甲/乙")
        self.assertEqual(song["duration"], 180000)
        self.assertEqual(song["picUrl"], "https://img1.kuwo.cn/star/albumcover/800/a/b.jpg")

    @patch.object(kuwo, "_album_info", return_value=None)
    @patch.object(kuwo.net, "get_json")
    def test_search_and_deduplicate(self, get_json, _album):
        get_json.return_value = {"abslist": [
            {"DC_TARGETID": "1", "SONGNAME": "歌一", "ARTIST": "歌手"},
            {"DC_TARGETID": "1", "SONGNAME": "重复", "ARTIST": "歌手"},
            {"DC_TARGETID": "2", "SONGNAME": "歌二", "ARTIST": "歌手"},
        ]}
        songs = kuwo.search_songs("关键词", page=2, page_size=30, timeout=4)
        self.assertEqual([s["id"] for s in songs], ["1", "2"])
        self.assertEqual(get_json.call_args.kwargs["params"]["pn"], 1)
        self.assertEqual(get_json.call_args.kwargs["params"]["rn"], 30)

    def test_parse_word_and_translation(self):
        parsed = kuwo._parse_lyric("[00:01.00]你好<100,200>你<300,400>好\n[00:01.00]<0,0>你好")
        self.assertEqual(parsed["original"][0][0], 1000)
        self.assertIsInstance(parsed["original"][0][2], list)
        self.assertEqual(parsed["translated"][0][2], "你好")

    @patch.object(kuwo, "_fetch_lyric", return_value="")
    @patch.object(kuwo, "_mobile_lyric", return_value={"original": [[0, 1000, "回退歌词"]]})
    def test_mobile_fallback(self, mobile, _encrypted):
        result = kuwo.get_lyrics({"id": "12345"})
        self.assertEqual(result["original"][0][2], "回退歌词")
        mobile.assert_called_once_with("12345", None)


if __name__ == "__main__":
    unittest.main()
