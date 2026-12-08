import tempfile
import unittest
from datetime import date
from pathlib import Path

from profiles import Profiles


class ViewingStatsTests(unittest.TestCase):
    def test_stats_isolate_profiles_deduplicate_retries_and_group_by_period(self):
        with tempfile.TemporaryDirectory() as root:
            db_path = Path(root) / "viewing.sqlite3"
            store = Profiles(db_path)
            first = store.create({"name": "Cam", "genre": "Animation", "avatar": "bunny"})
            second = store.create({"name": "Alex", "genre": "", "avatar": "moon"})
            today = date(2026, 12, 8)
            event = {"profile": first["id"], "video": "A", "event": "event-1", "milliseconds": 9000}
            store.watch(event, today)
            store.watch(event, today)
            store.watch({**event, "event": "event-2"}, date(2026, 12, 1))
            store.watch({**event, "event": "event-3", "video": "B"}, date(2026, 8, 24))
            store.watch({**event, "event": "event-4", "profile": second["id"]}, today)

            restored = Profiles(db_path)
            self.assertEqual(len(restored.list()), 2)
            week = restored.stats(first["id"], "week", today)
            self.assertEqual(len(week["points"]), 7)
            self.assertEqual(week["milliseconds"], 9000)
            month = restored.stats(first["id"], "month", today)
            self.assertEqual(month["milliseconds"], 18000)
            self.assertEqual(month["videos"], 1)
            year = restored.stats(first["id"], "year", today)
            self.assertEqual(len(year["points"]), 12)
            self.assertEqual(year["points"][-1], {"start": "2026-12-01", "milliseconds": 18000})
            self.assertEqual(year["videos"], 2)
            self.assertEqual(restored.stats(second["id"], "year", today)["milliseconds"], 9000)

    def test_invalid_profiles_and_viewing_intervals_are_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            store = Profiles(Path(root) / "viewing.sqlite3")
            with self.assertRaises(ValueError):
                store.create({"name": " ", "genre": "Action", "avatar": "bunny"})
            with self.assertRaises(ValueError):
                store.watch({"milliseconds": 25000})
