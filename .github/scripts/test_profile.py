"""Offline checks for the scheduled profile refresh."""
from datetime import date, timedelta
import unittest
from xml.etree import ElementTree

import activity


def sample(**overrides):
    return dict({"owner": {"login": "s-mp"}, "private": False, "visibility": "public",
                 "archived": False, "disabled": False, "fork": False, "name": "example",
                 "pushed_at": "2026-09-18T12:00:00Z", "size": 12}, **overrides)


def calendar():
    parser = activity.Calendar()
    for index in reversed(range(370)):
        day = date(2025, 1, 1) + timedelta(days=index)
        parser.feed(f'<td id="day-{index}" data-date="{day}" data-level="1"></td>')
    for index in range(370):
        parser.feed(f'<tool-tip for="day-{index}">1 contribution on a day.</tool-tip>')
    return parser


class ProfileTests(unittest.TestCase):
    def test_only_original_public_projects(self):
        for change in ({"private": True}, {"visibility": "private"}, {"fork": True},
                       {"archived": True}, {"disabled": True}, {"name": "s-mp"},
                       {"owner": {"login": "other"}}, {"name": "bad](url)"}, {"size": 0}):
            with self.subTest(change=change):
                self.assertEqual(activity.project_lines([sample(**change)]), "")
        rows = [sample(name=f"sample-{i}", pushed_at=f"2026-09-0{i}T00:00:00Z") for i in range(1, 6)]
        projects = activity.project_lines(rows)
        self.assertEqual(projects.count("https://github.com/s-mp/"), 4)
        self.assertIn("sample-5", projects.splitlines()[2])
        self.assertNotIn("sample-1", projects)

    def test_incomplete_input_fails(self):
        parser = calendar()
        del parser.counts["day-35"]
        with self.assertRaises(ValueError):
            parser.history()

    def test_date_windows_and_graphics(self):
        parser = calendar()
        parser.counts["day-339"] = 7
        parser.counts["day-340"] = 4
        history = parser.history()
        self.assertEqual(activity.metrics(history), (374, 365, 33))
        for compact in (True, False):
            svg = activity.render(history, compact)
            ElementTree.fromstring(svg)
            self.assertIn("prefers-reduced-motion", svg)

    def test_handwritten_sections_survive_and_refresh_is_repeatable(self):
        text = ("Header\n<!-- projects:start -->\n<!-- projects:end -->\n"
                "Credits\n<!-- activity:start -->\n<!-- activity:end -->\nFooter")
        history = calendar().history()
        updated = activity.update(text, history, "New project")
        self.assertEqual(activity.update(updated, history, "New project"), updated)
        self.assertTrue(updated.startswith("Header"))
        self.assertIn("Credits", updated)
        self.assertTrue(updated.endswith("Footer"))
        self.assertNotIn("New project", activity.update(updated, history, ""))
        with self.assertRaises(ValueError):
            activity.update(text.replace("<!-- projects:end -->", ""), history, "")
