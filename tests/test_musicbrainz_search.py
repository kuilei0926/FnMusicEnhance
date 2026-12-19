#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import unittest
from unittest.mock import patch

from app.server.search.platforms import musicbrainz
from app.server.search.sources import SOURCE_REGISTRY


class MusicBrainzTests(unittest.TestCase):
    def setUp(self):
        with musicbrainz._detail_cache_lock:
            musicbrainz._detail_cache.clear()
        musicbrainz._last_request_at = 0

    def test_registered_without_lyrics(self):
        self.assertIs(SOURCE_REGISTRY["musicbrainz"]["impl"], musicbrainz)
        self.assertEqual(
            SOURCE_REGISTRY["musicbrainz"]["capabilities"],
            ["searchSongs", "searchCovers"],
        )

    def test_build_query_prefers_title_artist_splits(self):
        query = musicbrainz._build_query("17 Avril Lavigne")
        self.assertIn('recording:"17" AND artist:"Avril Lavigne"', query)
        self.assertIn('"17 Avril Lavigne"', query)

    def test_build_structured_query(self):
        self.assertEqual(
            musicbrainz._build_structured_query("17", "Avril Lavigne"),
            '(recording:"17" AND artist:"Avril Lavigne")^4',
        )
        self.assertEqual(
            musicbrainz._build_structured_query("17", ""),
            'recording:"17"',
        )

    def test_join_artist_credit_preserves_joinphrase(self):
        self.assertEqual(
            musicbrainz._join_artist_credit([
                {"name": "A", "joinphrase": " feat. "},
                {"name": "B"},
            ]),
            "A feat. B",
        )

    def test_map_recording(self):
        song = musicbrainz._map_recording({
            "id": "recording-id", "title": "歌曲", "length": 180000,
            "artist-credit": [{"name": "歌手"}],
            "releases": [{
                "id": "release-id", "title": "专辑", "date": "2020-01-02",
                "artist-credit": [{"name": "专辑歌手"}],
                "media": [{"position": 2, "tracks": [{"number": "3"}]}],
            }],
        })
        self.assertEqual(song["artist"], "歌手")
        self.assertEqual(song["album"], "专辑")
        self.assertEqual(song["duration"], 180000)
        self.assertEqual(song["trackNumber"], "3")
        self.assertEqual(song["discNumber"], "2")
        self.assertEqual(
            song["picUrl"],
            "https://coverartarchive.org/release/release-id/front",
        )

    def test_map_recording_supports_singular_track_field(self):
        song = musicbrainz._map_recording({
            "id": "id", "title": "歌曲",
            "releases": [{
                "id": "release", "title": "专辑", "date": "2024",
                "media": [{"position": 1, "track": [{"number": "7"}]}],
            }],
        })
        self.assertEqual(song["trackNumber"], "7")

    def test_map_recording_without_release(self):
        song = musicbrainz._map_recording({
            "id": "id", "title": "单曲", "artist-credit": [{"name": "歌手"}],
        })
        self.assertEqual(song["picUrl"], "")
        self.assertEqual(song["album"], "")

    def test_extract_genres_sorted_by_count(self):
        self.assertEqual(
            musicbrainz._extract_genres({
                "genres": [
                    {"name": "摇滚", "count": 2},
                    {"name": "流行", "count": 9},
                ],
            }),
            ["流行", "摇滚"],
        )

    def test_extract_work_credits(self):
        composers, lyricists = musicbrainz._extract_credits({
            "relations": [
                {"type": "composer", "artist": {"name": "作曲"}},
                {"type": "lyricist", "artist": {"name": "作词"}},
                {"type": "writer", "artist": {"name": "词曲"}},
            ],
        })
        self.assertEqual(composers, ["作曲", "词曲"])
        self.assertEqual(lyricists, ["作词", "词曲"])

    @patch.object(musicbrainz.net, "get_json")
    def test_search_songs_maps_api_results(self, get_json):
        get_json.return_value = {"recordings": [{
            "id": "mbid", "title": "晴天",
            "artist-credit": [{"name": "周杰伦"}],
        }]}
        songs = musicbrainz.search_songs("晴天 周杰伦", page=2, page_size=10)
        self.assertEqual(len(songs), 1)
        self.assertEqual(songs[0]["title"], "晴天")
        self.assertEqual(get_json.call_args.kwargs["params"]["offset"], 10)
        self.assertIn("User-Agent", get_json.call_args.kwargs["headers"])

    @patch.object(musicbrainz.net, "get_json")
    def test_search_songs_uses_structured_title_and_artist(self, get_json):
        get_json.return_value = {"recordings": []}
        musicbrainz.search_songs(title="17", artist="Avril Lavigne")
        query = get_json.call_args.kwargs["params"]["query"]
        self.assertEqual(query, '(recording:"17" AND artist:"Avril Lavigne")^4')

    @patch.object(musicbrainz, "search_songs")
    def test_search_covers_filters_incomplete_metadata(self, search_songs):
        search_songs.return_value = [
            {"picUrl": "https://coverartarchive.org/a", "title": "A",
             "artist": "B", "album": "C", "date": "2024"},
            {"picUrl": "https://coverartarchive.org/b", "title": "A",
             "artist": "B", "album": "", "date": "2024"},
            {"picUrl": ""},
        ]
        self.assertEqual(len(musicbrainz.search_covers("关键词")), 1)
        self.assertFalse(search_songs.call_args.kwargs["enrich"])


if __name__ == "__main__":
    unittest.main()
