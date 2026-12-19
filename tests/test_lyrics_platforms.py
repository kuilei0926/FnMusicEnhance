#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import unittest
from unittest.mock import patch

from app.server.search.platforms import (
    amll, lrclib, musixmatch, petitlyrics, simpmusic, spotify, unison,
)
from app.server.search.platforms._lyrics_common import ttml_to_structured
from app.server.search.sources import SOURCE_REGISTRY


class LyricsPlatformTests(unittest.TestCase):
    def test_all_platforms_registered_with_expected_capabilities(self):
        expected = {
            "lrclib": ["searchSongs", "getLyrics"],
            "musixmatch": ["searchSongs", "searchCovers", "getLyrics"],
            "petitlyrics": ["getLyrics"],
            "simpmusic": ["searchSongs", "getLyrics"],
            "spotify": ["searchSongs", "searchCovers", "getLyrics"],
            "unison": ["searchSongs", "getLyrics"],
            "amll": ["searchSongs", "getLyrics"],
        }
        for sid, capabilities in expected.items():
            self.assertIsNotNone(SOURCE_REGISTRY[sid]["impl"])
            self.assertEqual(SOURCE_REGISTRY[sid]["capabilities"], capabilities)

    def test_ttml_parser_preserves_word_timing(self):
        ttml = ('<tt xmlns="http://www.w3.org/ns/ttml"><body><div>'
                '<p begin="00:00:01.000" end="00:00:03.000">'
                '<span begin="00:00:01.000" end="00:00:01.500">Hello</span>'
                '<span begin="00:00:01.500" end="00:00:02.000"> world</span>'
                '</p></div></body></tt>')
        rows = ttml_to_structured(ttml)
        self.assertEqual(rows[0][0:2], [1000, 3000])
        self.assertEqual(rows[0][2][0], [1000, 1500, "Hello"])

    @patch.object(lrclib.net, "get_json")
    def test_lrclib_search_and_mapping(self, get_json):
        get_json.return_value = [{
            "id": 12, "trackName": "晴天", "artistName": "周杰伦",
            "albumName": "叶惠美", "duration": 269, "syncedLyrics": "[00:01.00]天空",
        }]
        songs = lrclib.search_songs("晴天")
        self.assertEqual(songs[0]["id"], "12")
        self.assertEqual(songs[0]["duration"], 269000)
        self.assertEqual(get_json.call_args.kwargs["params"], {"q": "晴天"})

    @patch.object(simpmusic.net, "get_json")
    def test_simpmusic_search_mapping(self, get_json):
        get_json.return_value = {"data": [{
            "videoId": "vid", "songTitle": "晴天", "artistName": "周杰伦",
            "durationSeconds": 269,
        }]}
        songs = simpmusic.search_songs("晴天")
        self.assertEqual(songs[0]["internal"]["simpmusic_video_id"], "vid")
        self.assertEqual(songs[0]["duration"], 269000)

    @patch.object(unison.net, "get_json")
    def test_unison_search_mapping(self, get_json):
        get_json.return_value = {"data": [{
            "id": "row", "videoId": "video", "song": "晴天",
            "artist": "周杰伦", "duration": 269,
        }]}
        songs = unison.search_songs("晴天")
        self.assertEqual(songs[0]["id"], "video")
        self.assertEqual(songs[0]["internal"]["unison_id"], "row")

    @patch.object(amll.net, "get_json")
    def test_amll_search_mapping(self, get_json):
        get_json.return_value = {"data": {"items": [{
            "id": 123, "musicNames": ["晴天"], "artistNames": ["周杰伦"],
            "albumNames": ["叶惠美"],
        }]}}
        songs = amll.search_songs(title="晴天", artist="周杰伦")
        self.assertEqual(songs[0]["id"], "123")
        self.assertEqual(songs[0]["artist"], "周杰伦")

    def test_petitlyrics_xml_response_parser(self):
        xml = ('<root><status>00000000</status><song><lyricsId>1</lyricsId>'
               '<title>晴天</title><lyricsData>YWJj</lyricsData></song></root>')
        items = petitlyrics._parse_response(xml)
        self.assertEqual(items[0]["lyricsId"], "1")
        self.assertEqual(items[0]["lyricsData"], "YWJj")

    def test_musixmatch_richsync_parser(self):
        rows = musixmatch._parse_richsync(
            '[{"ts":1.0,"l":[{"c":"Hello","o":0},{"c":" world","o":0.5}]}]'
        )
        self.assertEqual(rows[0][0], 1000)
        self.assertEqual(rows[0][2][0][2], "Hello")

    def test_musixmatch_user_token_config(self):
        self.assertEqual(musixmatch._token({"config": {"usertoken": "test-token"}}), "test-token")

    @patch.object(musixmatch, "_api")
    def test_musixmatch_guest_token_request(self, api):
        musixmatch._cached_token = ""
        api.return_value = {"message": {"body": {"user_token": "guest-token"}}}
        self.assertEqual(musixmatch._token({}), "guest-token")
        self.assertEqual(api.call_args.args[0], "token.get")
        self.assertIn("t", api.call_args.args[1])
        musixmatch._cached_token = ""

    @patch.object(musixmatch, "_api")
    @patch.object(musixmatch, "_token", return_value="test-token")
    def test_musixmatch_search_and_lyrics(self, _token, api):
        api.return_value = {"message": {"header": {"status_code": 200}, "body": {
            "track_list": [{"track": {"track_id": 7, "track_name": "晴天",
                "artist_name": "周杰伦", "album_name": "叶惠美",
                "track_length": 269, "album_coverart_500x500": "https://img.test/7.jpg"}}]
        }}}
        songs = musixmatch.search_songs("晴天")
        self.assertEqual(songs[0]["id"], "7")
        api.return_value = {"message": {"header": {"status_code": 200}, "body": {
            "macro_calls": {"track.subtitles.get": {"message": {"body": {
                "subtitle_list": [{"subtitle": {"subtitle_body": "[00:01.00]天空"}}]
            }}}}
        }}}
        lyrics = musixmatch.get_lyrics(songs[0])
        self.assertEqual(lyrics["original"][0][2], "天空")

    def test_spotify_totp_and_syllable_parser(self):
        self.assertEqual(len(spotify._totp("secret", 1700000000000)), 6)
        rows = spotify._parse_spotify_lyrics({"lyrics": {
            "syncType": "SYLLABLE_SYNCED",
            "lines": [{"startTimeMs": "1000", "words": "hello",
                       "syllables": [{"startTimeMs": 1000, "endTimeMs": 1500,
                                      "numChars": 5}]}],
        }})
        self.assertEqual(rows[0][2][0], [1000, 1500, "hello"])

if __name__ == "__main__":
    unittest.main()
