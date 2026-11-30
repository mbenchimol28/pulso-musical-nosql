import json
import tempfile
import unittest
from pathlib import Path

from analytics.core import history, safe_output, video_id
from tools.publish_bi import validate


class TakeoutTests(unittest.TestCase):
    def test_platform_ad_and_repeat_records(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "history"
            folder.mkdir()
            row = {"time": "2026-06-01T03:02:01Z", "header": "YouTube",
                   "title": "Watched fixture", "titleUrl": "https://music.youtube.com/watch?v=AbcdefghIJK",
                   "products": ["YouTube"]}
            inputs = [row, row, {**row, "details": [{"name": "From Google Ads"}]},
                      {**row, "title": "Visited feature", "titleUrl": "https://example.org"},
                      {**row, "time": "not-a-date"}]
            (folder / "watch-history.json").write_text(json.dumps(inputs), encoding="utf-8")
            events = list(history(root))
        self.assertEqual([e["status"] for e in events], ["valid", "valid", "ads", "excluded", "invalid"])
        self.assertEqual([e["platform"] for e in events], ["music", "music", "music", "video", "music"])
        self.assertNotEqual(events[0]["id"], events[1]["id"])

    def test_video_id_allows_only_supported_hosts_and_paths(self):
        key = "AbcdefghIJK"
        for url in (f"https://youtu.be/{key}", f"https://www.youtube.com/shorts/{key}"):
            self.assertEqual(video_id(url), key)
        self.assertIsNone(video_id(f"https://example.org/watch?v={key}"))
        self.assertIsNone(video_id(f"https://www.youtube.com/playlist?v={key}"))

    def test_output_under_git_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".git").mkdir()
            with self.assertRaisesRegex(ValueError, "Git"):
                safe_output(root / "child")

    def test_private_snapshot_cannot_be_promoted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = {"name": "fixture", "sha256": "0" * 64}
            (root / "controles.json").write_text(json.dumps({
                "mode": "takeout", "source": source, "sentinel": "PRIVATE-FIXTURE-DO-NOT-PUBLISH"
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "base pública"):
                validate(root, source, {})
