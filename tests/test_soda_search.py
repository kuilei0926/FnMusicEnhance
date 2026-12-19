import sys
from pathlib import Path
import os
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / "app" / "server"
sys.path.insert(0, str(ROOT))

from search.platforms import soda


class SodaSearchTests(unittest.TestCase):
    def test_search_uses_mobile_endpoint_and_reads_all_groups(self):
        tracks = [
            {"id": "track-1", "name": "第一首", "album": {"name": "专辑"}},
            {"id": "track-2", "name": "第二首", "album": {"name": "专辑"}},
        ]
        payload = {
            "result_groups": [
                {"data": [{"entity": {"track": tracks[0]}}]},
                {"data": [
                    {"entity": {"track": tracks[0]}},
                    {"entity": {"track": tracks[1]}},
                ]},
            ]
        }
        with patch.dict(os.environ, {
                "SODA_COOKIE": "sid=test-cookie",
                "SODA_X_HELIOS": "test-helios",
                "SODA_X_MEDUSA": "test-medusa",
        }), patch.object(
                soda.net, "get_json_detailed", return_value=(payload, {"ok": True, "httpStatus": 200})
        ) as request:
            items = soda.search_songs("周杰伦", page=2, page_size=7, timeout=3)

        self.assertEqual([item["id"] for item in items], ["track-1", "track-2"])
        self.assertEqual(items.diagnostic["status"], "MATCHED")
        args, kwargs = request.call_args
        self.assertEqual(args[0], soda.SEARCH_URL)
        self.assertEqual(kwargs["params"]["cursor"], 7)
        self.assertEqual(kwargs["params"]["count"], 7)
        self.assertTrue(kwargs["params"]["cdid"])
        self.assertTrue(kwargs["params"]["device_id"])
        self.assertEqual(kwargs["headers"]["Cookie"], "sid=test-cookie")
        self.assertEqual(kwargs["headers"]["X-Helios"], "test-helios")
        self.assertEqual(kwargs["headers"]["X-Medusa"], "test-medusa")
        self.assertEqual(kwargs["headers"]["User-Agent"], "LunaPC/3.4.0(388267242)")

    def test_empty_search_response_is_reported_as_source_error(self):
        with patch.object(
            soda.net,
            "get_json_detailed",
            return_value=(None, {
                "ok": False,
                "httpStatus": 200,
                "errorType": "PARSE_ERROR",
                "bytes": 0,
            }),
        ):
            items = soda.search_songs("周杰伦")

        self.assertEqual(items, [])
        self.assertEqual(items.diagnostic["status"], "SOURCE_ERROR")
        self.assertEqual(items.diagnostic["errorType"], "PARSE_ERROR")
        self.assertIn("SODA_COOKIE", items.diagnostic["reason"])

    def test_non_dictionary_status_info_does_not_break_search(self):
        with patch.object(
                soda.net,
                "get_json_detailed",
                return_value=({"status_info": "unexpected", "result_groups": []},
                              {"ok": True, "httpStatus": 200}),
        ):
            items = soda.search_songs("周杰伦")

        self.assertEqual(items, [])
        self.assertEqual(items.diagnostic["status"], "NO_RESULT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
