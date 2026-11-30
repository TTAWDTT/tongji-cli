import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from tongji_cli import session
from tongji_cli.browser_session import open_session

IAM_URL = "https://iam.tongji.edu.cn/idp"


def in_session(profile, action):
    with sync_playwright() as pw:
        context = open_session(pw, profile)
        try:
            return action(context)
        finally:
            context.close()


class SessionTest(unittest.TestCase):
    def test_exported_cookies_restore_into_an_empty_profile(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            source, target = home / "source", home / "fresh"
            state_file = home / "state.json"

            in_session(source, lambda context: context.add_cookies(
                [{"name": "x", "value": "fixture", "url": IAM_URL, "httpOnly": True}]))

            with patch.object(session, "PROFILE", source):
                exported = session.export(state_file)
            self.assertEqual(exported["cookies"], 1)
            self.assertEqual(state_file.stat().st_mode & 0o777, 0o600)
            self.assertNotIn("origins", json.loads(state_file.read_text()))

            with patch.object(session, "PROFILE", target):
                imported = session.restore(state_file)
            self.assertEqual(imported["imported"], 1)

            cookies = in_session(target, lambda context: context.cookies(IAM_URL))
            self.assertEqual([(c["name"], c["value"], c["httpOnly"]) for c in cookies], [("x", "fixture", True)])

    def test_export_refuses_to_overwrite_an_existing_file(self):
        with TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "state.json"
            state_file.write_text("{}")
            with self.assertRaises(ValueError):
                session.export(state_file)
