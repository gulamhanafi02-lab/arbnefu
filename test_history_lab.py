import csv
import tempfile
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date
from pathlib import Path

from history_lab import BRANCH, activity, chart, generate, git, sample_files, snapshots


class TimelineTests(unittest.TestCase):
    def test_calendar(self):
        end = date(2016, 2, 12)
        days = list(snapshots(2015, end, "builds"))
        self.assertEqual(days, sorted(set(days)))
        self.assertEqual(days, list(snapshots(2015, end, "builds")))
        self.assertEqual(days[0].strftime("%Y-%m"), "2015-01")
        self.assertEqual(days[-1].strftime("%Y-%m"), "2016-02")
        self.assertTrue(all(d.weekday() < 5 for d in days))
        self.assertLessEqual(days[-1], end)

    def test_presets(self):
        for preset in ("builds", "payments", "requests"):
            files = sample_files(date(2015, 1, 1), preset)
            self.assertEqual(len(files), 2 if preset == "payments" else 1)
            for content in files.values():
                self.assertTrue(list(csv.DictReader(content.splitlines())))

    def test_isolated_branch(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, "init", "-b", "main")
            git(repo, "-c", "user.name=Tester", "-c", "user.email=test@example.invalid",
                "commit", "--allow-empty", "-m", "First commit")
            original = git(repo, "rev-parse", "HEAD")
            (repo / "local.txt").write_text("keep", encoding="utf-8")
            total = generate(repo, 2015, date(2015, 12, 31), "requests")
            self.assertEqual(sum(activity(repo, BRANCH).values()), total)
            self.assertEqual(git(repo, "rev-parse", "HEAD"), original)
            self.assertEqual(git(repo, "status", "--porcelain"), "?? local.txt")
            self.assertEqual(git(repo, "log", BRANCH, "-1", "--format=%ae"), "timeline@example.invalid")
            self.assertIn("Synthetic timeline", git(repo, "show", BRANCH + ":README.md"))
            with self.assertRaisesRegex(ValueError, "already exists"):
                generate(repo, 2015, date(2015, 12, 31), "requests")

    def test_invalid_range(self):
        with self.assertRaises(ValueError):
            list(snapshots(2020, date(2015, 1, 1), "payments"))

    def test_svg(self):
        output = chart(Counter({(2015, 1): 3, (2016, 2): 2}), "One & two", True)
        ET.fromstring(output)
        self.assertIn("SYNTHETIC SAMPLE", output)
        self.assertIn("5 commits", output)
