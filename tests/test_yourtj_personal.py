import json
import unittest
from unittest.mock import patch

from tongji_cli import auth
from tongji_cli.yourtj import commands, personal
from tongji_cli.yourtj.api import ORIGIN


class _FakeResponse:
    def __init__(self, status, body, headers=None):
        self.status = status
        self._body = body if isinstance(body, (bytes, bytearray)) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.headers = headers or {"content-type": "application/json"}
        self.disposed = False

    def body(self):
        return self._body

    def json(self):
        return json.loads(self._body.decode("utf-8"))

    def dispose(self):
        self.disposed = True


class _FakeRequestContext:
    def __init__(self, handler):
        self.handler = handler
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        return self.handler("GET", url, kwargs)

    def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return self.handler("POST", url, kwargs)


class _FakeContext:
    def __init__(self, handler):
        self.request = _FakeRequestContext(handler)


class _FakePage:
    def __init__(self, url, context):
        self.url = url
        self.context = context
        self.goto_urls = []
        self.clicked = False

    def goto(self, url, **kwargs):
        self.goto_urls.append(url)
        if url == auth.SITES["yourtj"]:
            self.url = "https://f.yourtj.de/login?redirect=%2Fnotifications"

    def wait_for_timeout(self, ms):
        pass


class YourtjPersonalAndAuthTests(unittest.TestCase):
    def test_unread_preserves_absent_counts(self):
        def handler(method, url, kwargs):
            return _FakeResponse(200, {
                "code": 0,
                "result": {
                    "notifications": True,
                    "messages": False,
                    "inboxMail": True,
                    "claimable": False,
                    "moderationReports": False,
                    "badgeStyle": "dot",
                    "badgeCategories": ["mentions"],
                },
            })

        ctx = _FakeContext(handler)
        res = personal.unread(ctx)
        self.assertEqual(res["status"], "ok")
        item = res["items"][0]
        self.assertTrue(item["notifications"])
        self.assertIsNone(item["notification_count"])
        self.assertIsNone(item["message_count"])

    def test_notifications_and_my_content(self):
        def handler(method, url, kwargs):
            if "/api/forum/notifications" in url:
                self.assertIn("filter=unread", url)
                return _FakeResponse(200, {
                    "code": 0,
                    "result": {
                        "items": [
                            {
                                "id": 91,
                                "eventType": "reply",
                                "isRead": False,
                                "createdAt": "2026-10-05T10:00:00Z",
                                "title": "收到回复",
                                "content": "回复了你的帖子",
                                "actor": {"id": 5, "username": "peer"},
                                "topic": {"id": 300, "title": "选课请教", "url": "/p/post/300"},
                            }
                        ],
                        "hasNext": True,
                        "nextCursor": 91,
                        "unreadCount": 3,
                    },
                })
            if "/api/forum/user/my-content" in url:
                self.assertIn("contentType=post", url)
                return _FakeResponse(200, {
                    "code": 0,
                    "result": {
                        "items": [
                            {
                                "id": 444,
                                "contentType": "post",
                                "title": "回复 #7",
                                "excerpt": "我也是这个班",
                                "topicId": 300,
                                "postNo": 7,
                                "createdAt": "2026-10-05T11:00:00Z",
                                "processStatus": 1,
                                "hasPublishedVersion": True,
                            }
                        ],
                        "hasMore": False,
                        "nextCursorId": 0,
                    },
                })
            raise AssertionError(url)

        ctx = _FakeContext(handler)
        n = personal.notifications(ctx, unread_only=True)
        self.assertEqual(n["status"], "ok")
        self.assertEqual(n["next_cursor"], 91)
        self.assertEqual(n["items"][0]["url"], "https://f.yourtj.de/p/post/300")

        m = personal.my_content(ctx, "post")
        self.assertEqual(m["status"], "ok")
        self.assertEqual(m["items"][0]["url"], "https://f.yourtj.de/p/post/300/7")

    def test_bookmarks_drafts_messages_and_csrf_origin_on_post(self):
        def handler(method, url, kwargs):
            headers = kwargs.get("headers") or {}
            if url == f"{ORIGIN}/notifications":
                self.assertEqual(headers.get("X-Goose-Page"), "true")
                return _FakeResponse(200, {
                    "component": "notifications",
                    "props": {},
                    "layout": {"viewer": {"id": 42, "isAuthenticated": True}},
                })
            if url == f"{ORIGIN}/u/42/bookmarks":
                return _FakeResponse(200, {
                    "component": "user.profile",
                    "props": {
                        "bookmarks": [{"id": 1, "type": "topic", "topicId": 300, "title": "好课推荐", "url": "/p/post/300", "bookmarkedAt": "2026-10-01T00:00:00Z"}],
                        "pagination": {"page": 1, "hasNext": False},
                    },
                })
            if url == f"{ORIGIN}/drafts":
                return _FakeResponse(200, {
                    "component": "drafts",
                    "props": {
                        "total": 1,
                        "drafts": [{"id": 12, "title": "未发布草稿", "editUrl": "/publish?topicId=12", "categories": []}],
                        "pagination": {"page": 1, "hasNext": False},
                    },
                })
            if url == f"{ORIGIN}/messages":
                return _FakeResponse(200, {
                    "component": "messages",
                    "props": {
                        "conversations": [{"convId": 77, "peerId": 8, "peerUsername": "friend", "lastMsg": "你好", "unreadCount": 1, "peerUrl": "/u/8"}],
                    },
                })
            if method == "POST" and url == f"{ORIGIN}/api/forum/chat/messages":
                self.assertEqual(headers.get("Origin"), ORIGIN)
                self.assertTrue(headers.get("Referer", "").startswith(ORIGIN))
                payload = json.loads(kwargs["data"])
                self.assertEqual(payload["convId"], 77)
                return _FakeResponse(200, {
                    "code": 0,
                    "result": {
                        "list": [{"id": 500, "senderId": 8, "content": "明天一起自习？", "msgType": 1, "isRead": 0, "createdAt": "2026-10-05T12:00:00Z", "isSelf": False}],
                        "hasMoreBefore": False,
                        "nextBeforeId": 0,
                        "latestId": 500,
                    },
                })
            if method == "POST" and url == f"{ORIGIN}/api/inbox-mail/list":
                self.assertEqual(headers.get("Origin"), ORIGIN)
                return _FakeResponse(200, {
                    "code": 0,
                    "result": {
                        "items": [{"deliveryId": 901, "title": "社区公告信", "summary": "更新说明", "createdAt": "2026-10-01T00:00:00Z", "isRead": False, "isArchived": False, "claimState": "none", "claimable": False}],
                        "nextCursor": 0,
                    },
                })
            if method == "POST" and url == f"{ORIGIN}/api/inbox-mail/detail":
                self.assertEqual(headers.get("Origin"), ORIGIN)
                return _FakeResponse(200, {
                    "code": 0,
                    "result": {
                        "item": {"deliveryId": 901, "title": "社区公告信", "summary": "更新说明", "createdAt": "2026-10-01T00:00:00Z", "isRead": False, "isArchived": False, "claimState": "none", "claimable": False},
                        "message": {"schemaVersion": 1, "title": "社区公告信", "summary": "更新说明", "bodyMarkdown": "正文内容", "renderedHTML": "<p>正文内容</p>", "blocks": []},
                        "attachments": [],
                    },
                })
            raise AssertionError((method, url))

        ctx = _FakeContext(handler)
        self.assertEqual(personal.bookmarks(ctx)["items"][0]["topic_id"], 300)
        self.assertEqual(personal.drafts(ctx)["items"][0]["id"], 12)
        self.assertEqual(personal.messages(ctx)["items"][0]["conv_id"], 77)
        self.assertEqual(personal.message_show(ctx, 77)["items"][0]["body"], "明天一起自习？")
        self.assertEqual(personal.inbox_mail_list(ctx)["items"][0]["delivery_id"], 901)
        self.assertEqual(personal.inbox_mail_show(ctx, 901)["items"][0]["body"], "正文内容")

    def test_auth_observe_and_non_interactive_visit_never_auto_triggers_oauth(self):
        self.assertEqual(auth.SITES["yourtj"], "https://f.yourtj.de/notifications")

        # 200 + code 0 => authenticated
        ok_resp = _FakeResponse(200, {"code": 0, "result": {"notifications": False}})
        page = _FakePage("https://f.yourtj.de/notifications", _FakeContext(lambda *a: ok_resp))
        self.assertEqual(auth.observe(page, "yourtj"), "authenticated")
        self.assertTrue(ok_resp.disposed)

        # /login => login_required without calling API
        called = []
        login_page = _FakePage("https://f.yourtj.de/login?redirect=%2Fnotifications", _FakeContext(lambda *a: called.append(a)))
        self.assertEqual(auth.observe(login_page, "yourtj"), "login_required")
        self.assertEqual(called, [])

        # /register/tongji => login_required
        reg_page = _FakePage("https://f.yourtj.de/register/tongji", _FakeContext(lambda *a: called.append(a)))
        self.assertEqual(auth.observe(reg_page, "yourtj"), "login_required")

        # iam.tongji.edu.cn => login_required
        iam_page = _FakePage("https://iam.tongji.edu.cn/idp/authcenter/ActionAuthChain", _FakeContext(lambda *a: called.append(a)))
        self.assertEqual(auth.observe(iam_page, "yourtj"), "login_required")

        # 401 => login_required
        unauth_resp = _FakeResponse(401, {"code": 1, "messageCode": "auth.required"})
        page401 = _FakePage("https://f.yourtj.de/notifications", _FakeContext(lambda *a: unauth_resp))
        self.assertEqual(auth.observe(page401, "yourtj"), "login_required")
        self.assertTrue(unauth_resp.disposed)

        # 503 => unverified (transient failure, not logout)
        resp503 = _FakeResponse(503, {"code": 1})
        page503 = _FakePage("https://f.yourtj.de/notifications", _FakeContext(lambda *a: resp503))
        self.assertEqual(auth.observe(page503, "yourtj"), "unverified")
        self.assertTrue(resp503.disposed)

        # Non-interactive visit returns login_required without touching /api/auth/tongji
        clock = iter([0.0, 0.0, 0.1, 4.0, 4.1])
        visit_page = _FakePage("about:blank", _FakeContext(lambda *a: called.append(a)))
        with patch("tongji_cli.auth.time.monotonic", side_effect=lambda: next(clock)):
            state = auth.visit(visit_page, "yourtj", interactive=False)
        self.assertEqual(state, "login_required")
        self.assertEqual(visit_page.goto_urls, [auth.SITES["yourtj"]])

    def test_run_personal_maps_401_to_login_required_status(self):
        class Args:
            command = "yourtj"
            operation = "unread"

        ctx = _FakeContext(lambda *a: _FakeResponse(401, {"code": 1, "messageCode": "auth.required"}))
        res = commands.run_personal(Args(), ctx, None)
        self.assertEqual(res["status"], "login_required")


if __name__ == "__main__":
    unittest.main()
