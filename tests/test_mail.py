import unittest
from types import SimpleNamespace

from playwright.sync_api import sync_playwright

from tongji_cli import mail
from tongji_cli.common import QueryUnavailable
from tongji_cli.auth import SITES, observe, visit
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
        context = self.browser.new_context()
        self.addCleanup(context.close)
        self.page = context.new_page()

    def test_recognizes_login_and_unknown_page(self):
        self.page.route(SITES["mail"], lambda route: route.fulfill(
            content_type="text/html; charset=utf-8", body="<input type=password>"))
        self.page.goto(SITES["mail"])
        self.assertEqual(observe(self.page, "mail"), "login_required")
        self.page.set_content("<p>系统维护中</p>")
        self.assertEqual(observe(self.page, "mail"), "unverified")

    def test_restored_mail_tab_is_reused_without_reopening_login_page(self):
        url = SITES["mail"].rstrip("/") + mail.APP_PATH
        self.page.route(url, lambda route: route.fulfill(content_type="text/html; charset=utf-8",
            body='<span class="node_name"><span class="cnt">收件箱</span></span>'))
        self.page.goto(url)
        other = self.page.context.new_page()
        self.addCleanup(other.close)
        self.assertEqual(mail.browser_tab(self.page.context), self.page)
        self.assertEqual(visit(self.page, "mail", False), "authenticated")
        self.assertEqual(self.page.url, url)

    def test_inbox_pagination_and_read_by_id(self):
        html = """
        <span class=node_name><div class=cnt>收件箱</div></span>
        <section class=m-mail><div class=mail-totals>收件箱 (共 2 封, 1 封 未读)</div>
        <div class=u-page><button class=u-page-btn>选择页</button><span class=u-page-btntext>1/2</span>
        <a onclick="second()">2/2</a></div>
        <div class=j-maillist><table><tr class="j-mail unread" mid="id1">
        <td class=j-fromto data-email="demo@example.org">甲</td><td class=subject>同一主题</td>
        <td class=time><span title="2026-12-03">今天</span></td></tr></table></div></section>
        <script>
        function second() {
          document.querySelector('.u-page-btntext').textContent = '2/2';
          document.querySelector('.j-mail').setAttribute('mid','id:2');
        }
        document.querySelector('.subject').onclick = () => {
          document.querySelector('.m-mail').hidden = true;
          document.body.insertAdjacentHTML('beforeend','<section class=m-read><h3 class=subject>同一主题</h3><iframe class=j-mail-content src="/coremail/XT/jsp/viewMailHTML.jsp?mid=id%3A2"></iframe></section>');
        };
        </script>"""
        self.page.route("**/viewMailHTML.jsp?*", lambda route: route.fulfill(
            content_type="text/html; charset=utf-8", body="<p>来信正文</p>"))
        self.page.route(SITES["mail"], lambda route: route.fulfill(content_type="text/html; charset=utf-8", body=html))
        self.page.goto(SITES["mail"])
        listing = mail.run(SimpleNamespace(operation="inbox", page=1), self.page)
        self.assertEqual((listing["total"], listing["pages"], listing["items"][0]["unread"]), (2, 2, True))
        with self.assertRaisesRegex(QueryUnavailable, "没有找到"):
            mail.run(SimpleNamespace(operation="show", page=1, id="id:2"), self.page)
        item, = mail.run(SimpleNamespace(operation="show", page=2, id="id:2"), self.page)["items"]
        self.assertEqual((item["id"], item["sender"], item["body"]), ("id:2", "demo@example.org", "来信正文"))

    def test_explicitly_empty_inbox_and_invalid_page(self):
        self.page.set_content('<span class=node_name><i class=cnt>收件箱</i></span>'
                              '<section class=m-mail><div class=mail-totals>收件箱 (共 0 封)</div></section>')
        self.assertEqual(mail.run(SimpleNamespace(operation="inbox", page=1), self.page)["items"], [])
        with self.assertRaisesRegex(QueryUnavailable, "共有 1 页"):
            mail.run(SimpleNamespace(operation="inbox", page=2), self.page)
