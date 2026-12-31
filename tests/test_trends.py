import unittest
from datetime import datetime, timezone
from unittest.mock import Mock

from factory.trends import PlatformTrendDiscovery, normalize_tiktok_import, score_candidate


class TrendDiscoveryTests(unittest.TestCase):
    def test_score_is_bounded_and_prefers_fresher_content(self):
        now = datetime(2026, 12, 31, tzinfo=timezone.utc)
        fresh = {"published": now.isoformat(), "views": 50000, "likes": 5000,
                 "comments": 100, "niche": "science", "platform": "youtube"}
        stale = dict(fresh, published="2026-12-01T00:00:00+00:00")
        self.assertGreaterEqual(score_candidate(fresh, now), score_candidate(stale, now))
        self.assertLessEqual(score_candidate(fresh, now), 100)

    def test_tiktok_import_is_normalized_and_source_labelled(self):
        rows = normalize_tiktok_import(
            [{"hashtag": "#robotics", "posts": "1200", "views": "90000",
              "niche": "engineering"}], "de")
        self.assertEqual(rows[0]["title"], "#robotics")
        self.assertEqual(rows[0]["platform"], "tiktok")
        self.assertEqual(rows[0]["market"], "DE")
        self.assertEqual(rows[0]["source"], "tiktok_creative_center")
        self.assertIn("90,000 views", rows[0]["summary"])

    def test_tiktok_import_rejects_bad_payloads(self):
        with self.assertRaises(ValueError):
            normalize_tiktok_import({"hashtag": "not-a-list"})
        with self.assertRaises(ValueError):
            normalize_tiktok_import([{"hashtag": "x"}], "Germany")
        with self.assertRaises(ValueError):
            normalize_tiktok_import([{"hashtag": ""}])

    def test_youtube_discovery_enriches_search_results(self):
        def response(payload):
            item = Mock()
            item.raise_for_status.return_value = None
            item.json.return_value = payload
            return item

        get = Mock(side_effect=[
            response({"items": [{"id": {"videoId": "abc"}, "snippet": {
                "title": "New battery", "description": "Research summary",
                "publishedAt": "2026-12-31T10:00:00Z"}}]}),
            response({"items": [{"id": "abc", "statistics": {
                "viewCount": "12000", "likeCount": "800", "commentCount": "40"}}]}),
        ])
        items = PlatformTrendDiscovery(get=get).youtube(
            "test-key", "DE", ["battery"], max_niches=1)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["platform"], "youtube")
        self.assertEqual(items[0]["views"], 12000)
        self.assertEqual(items[0]["market"], "DE")
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args_list[0].kwargs["timeout"], (5, 15))

    def test_youtube_without_key_makes_no_requests(self):
        get = Mock()
        self.assertEqual(PlatformTrendDiscovery(get=get).youtube("", "DE", ["science"]), [])
        get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
