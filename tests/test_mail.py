import unittest

from playwright.sync_api import sync_playwright

from tongji_cli.auth import SITES, observe
from tongji_cli.browser_session import CHANNEL


class MailTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = sync_playwright().start()
        cls.browser = cls.engine.chromium.launch(channel=CHANNEL)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.engine.stop()

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)

    def test_recognizes_login_and_unknown_page(self):
        self.page.route(SITES["mail"], lambda route: route.fulfill(
            content_type="text/html; charset=utf-8", body="<input type=password>"))
        self.page.goto(SITES["mail"])
        self.assertEqual(observe(self.page, "mail"), "login_required")
        self.page.set_content("<p>系统维护中</p>")
        self.assertEqual(observe(self.page, "mail"), "unverified")
