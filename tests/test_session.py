import contextlib
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from tongji_cli import cli, session
from tongji_cli.browser_session import open_session
from tongji_cli.common import QueryUnavailable

IAM_URL = "https://iam.tongji.edu.cn/idp"
FIXTURE_COOKIES = [
    {"name": "SESSION", "value": "fixture-session", "url": IAM_URL, "httpOnly": True},
    {"name": "x", "value": "fixture-long-lived", "url": IAM_URL, "sameSite": "Lax"},
]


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

            in_session(source, lambda context: context.add_cookies(FIXTURE_COOKIES))

            with patch.object(session, "PROFILE", source):
                exported = session.export(state_file)
            self.assertEqual(exported["cookies"], 2)
            self.assertEqual(state_file.stat().st_mode & 0o777, 0o600)
            state = json.loads(state_file.read_text())
            self.assertNotIn("origins", state)

            with patch.object(session, "PROFILE", target):
                imported = session.restore(state_file)
            self.assertEqual(imported["imported"], 2)

            cookies = in_session(target, lambda context: context.cookies(IAM_URL))
            by_name = {cookie["name"]: cookie for cookie in cookies}
            self.assertEqual(by_name["SESSION"]["value"], "fixture-session")
            self.assertTrue(by_name["SESSION"]["httpOnly"])
            self.assertEqual(by_name["SESSION"]["expires"], -1)
            self.assertEqual(by_name["x"]["sameSite"], "Lax")

    def test_export_refuses_to_overwrite_an_existing_file(self):
        with TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "state.json"
            state_file.write_text("keep me")
            with self.assertRaises(QueryUnavailable):
                session.export(state_file)
            self.assertEqual(state_file.read_text(), "keep me")

    def test_import_reports_a_malformed_file_before_starting_the_browser(self):
        for content in ("[]", "null", '"abc"', "{not json}", '{"cookies": "nope"}', "{}"):
            with self.subTest(content=content), TemporaryDirectory() as tmp:
                state_file = Path(tmp) / "state.json"
                state_file.write_text(content)
                with patch.object(session, "open_session") as open_mock:
                    with self.assertRaises(QueryUnavailable):
                        session.restore(state_file)
                    open_mock.assert_not_called()

    def test_import_reports_a_missing_file(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaises(QueryUnavailable):
                session.restore(Path(tmp) / "absent.json")

    def test_cli_prints_the_session_error_instead_of_a_traceback(self):
        args = SimpleNamespace(command="session", operation="import", path="state.json", json=True)
        with patch.object(cli, "session_run", side_effect=QueryUnavailable("登录态文件缺少 cookies 列表")):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                cli.run(args)
        self.assertEqual(json.loads(output.getvalue()), {"session": {"status": "unverified", "detail": "登录态文件缺少 cookies 列表"}})
