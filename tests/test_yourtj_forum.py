import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from tongji_cli import cli
from tongji_cli.common import QueryUnavailable
from tongji_cli.yourtj import api, forum


def _json_bytes(obj):
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


class YourtjApiAndForumTests(unittest.TestCase):
    def test_same_origin_guard_blocks_external_and_http(self):
        with self.assertRaises(QueryUnavailable):
            api.ensure_same_origin("http://f.yourtj.de/api/forum/search")
        with self.assertRaises(QueryUnavailable):
            api.ensure_same_origin("https://example.org/api/forum/search")
        with self.assertRaises(QueryUnavailable):
            api.ensure_same_origin("https://f.yourtj.de:8443/api/forum/search")
        self.assertEqual(api.ensure_same_origin("https://f.yourtj.de/api/forum/search"), "https://f.yourtj.de/api/forum/search")

    def test_envelope_error_branches(self):
        # HTTP 200 with non-zero code must fail
        with self.assertRaises(QueryUnavailable) as ctx:
            api.unwrap_forum_envelope(200, {}, _json_bytes({"code": 1, "messageCode": "topic.notFound"}))
        self.assertIn("topic.notFound", str(ctx.exception))

        # HTTP 401 raises LoginRequired
        with self.assertRaises(api.LoginRequired):
            api.unwrap_forum_envelope(401, {}, _json_bytes({"code": 1, "messageCode": "auth.required"}))

        # HTTP 403 CSRF rejected
        with self.assertRaises(QueryUnavailable) as ctx:
            api.unwrap_forum_envelope(403, {}, _json_bytes({"code": 1, "messageCode": "auth.csrf.rejected"}))
        self.assertIn("auth.csrf.rejected", str(ctx.exception))

        # HTTP 429 carries Retry-After
        with self.assertRaises(QueryUnavailable) as ctx:
            api.unwrap_forum_envelope(429, {"Retry-After": "15"}, _json_bytes({"code": 1}))
        self.assertIn("15 秒", str(ctx.exception))

        # HTTP 503 reports transient unavailability
        with self.assertRaises(QueryUnavailable) as ctx:
            api.unwrap_forum_envelope(503, {}, _json_bytes({"code": 1}))
        self.assertIn("503", str(ctx.exception))

        # PagePayload error / login / HTML rejection
        with self.assertRaises(QueryUnavailable):
            api.unwrap_page_payload(200, {}, _json_bytes({"component": "error", "props": {"code": "404", "title": "Not Found"}}))
        with self.assertRaises(api.LoginRequired):
            api.unwrap_page_payload(200, {}, _json_bytes({"component": "login", "props": {}}))
        with self.assertRaises(QueryUnavailable):
            api.unwrap_page_payload(200, {}, b"<html><body>not json</body></html>")
        with self.assertRaises(api.LoginRequired):
            api.unwrap_page_payload(302, {"Location": "/login?redirect=%2Fdrafts"}, b"")

    def test_categories_and_topics_by_category_name(self):
        home_payload = {
            "component": "home",
            "props": {},
            "layout": {
                "sidebar": {
                    "categories": [
                        {"id": 10, "label": "校园生活", "url": "/c/campus-life/10"},
                        {"id": 20, "label": "选课交流", "url": "/c/courses/20"},
                    ]
                }
            },
        }
        cat_payload = {
            "component": "category",
            "props": {
                "category": {"id": 10, "name": "校园生活"},
                "topics": [
                    {
                        "id": 501,
                        "title": "嘉定食堂测评",
                        "description": "整理了几个窗口的口味",
                        "url": "/p/post/501",
                        "author": {"id": 9, "username": "alice", "nickname": "小爱"},
                        "categories": [{"id": 10, "name": "校园生活"}],
                        "replyCount": 4,
                        "viewCount": 88,
                        "likeCount": 12,
                        "lastUpdateTime": "2026-10-01T12:00:00Z",
                        "solved": False,
                    }
                ],
                "pagination": {"page": 1, "nextPage": 2, "hasNext": True},
            },
        }
        seen = []

        def fake_page(path, params=None):
            seen.append((path, params))
            if path == "/":
                return home_payload, "https://f.yourtj.de/"
            return cat_payload, "https://f.yourtj.de" + path

        with patch("tongji_cli.yourtj.forum.public_page_json", side_effect=fake_page):
            cats = forum.categories()
            self.assertEqual(cats["status"], "ok")
            self.assertEqual(cats["items"][0]["slug"], "campus-life")

            res = forum.topics(sort="hot", category="校园生活", page=2)
            self.assertEqual(res["status"], "ok")
            self.assertEqual(res["items"][0]["id"], 501)
            self.assertEqual(res["items"][0]["author"], "小爱 (alice)")
            self.assertTrue(res["has_next"])
            self.assertEqual(seen[-1], ("/c/campus-life/10/l/hot", {"page": 2}))

    def test_topic_show_modes_and_tombstones(self):
        page_payload = {
            "component": "topic.detail",
            "props": {
                "topic": {
                    "id": 88,
                    "title": "转专业经验",
                    "url": "/p/post/88",
                    "author": {"id": 2, "username": "bob"},
                    "categories": [{"id": 3, "name": "学业"}],
                    "createdAt": "2026-09-01T08:00:00Z",
                    "updatedAt": "2026-09-02T09:00:00Z",
                    "replyCount": 3,
                    "viewCount": 120,
                    "likeCount": 15,
                    "solved": True,
                },
                "postStream": {
                    "posts": [
                        {"id": 1001, "postNo": 1, "content": "主楼正文", "author": {"id": 2, "username": "bob"}, "createdAt": "2026-09-01T08:00:00Z", "likeCount": 5},
                        {"id": 1002, "postNo": 2, "content": "", "renderedContent": "<p>匿名回复</p>", "isAnonymous": True, "author": {"label": "匿名用户"}, "createdAt": "2026-09-01T09:00:00Z", "isSolution": True},
                        {"id": 1003, "postNo": 3, "content": "已删", "isAuthorDeleted": True, "author": {"id": 3, "username": "carol"}},
                    ],
                    "hasAfter": True,
                    "afterPostNo": 3,
                    "total": 10,
                    "maxPostNo": 10,
                },
            },
        }
        with patch("tongji_cli.yourtj.forum.public_page_json", return_value=(page_payload, "https://f.yourtj.de/p/post/88")):
            res = forum.topic_show(88)
            self.assertEqual(res["status"], "ok")
            posts = res["items"][0]["posts"]
            self.assertEqual(posts[0]["body"], "主楼正文")
            self.assertEqual(posts[1]["author"], "匿名用户")
            self.assertEqual(posts[1]["body"], "匿名回复")
            self.assertTrue(posts[1]["is_solution"])
            self.assertEqual(posts[2]["body"], "[作者已删除]")

        # --after window pagination
        window = {
            "posts": [{"id": 1004, "postNo": 4, "content": "四楼内容", "author": {"id": 4, "username": "dave"}}],
            "hasAfter": False,
            "afterPostNo": 4,
            "total": 4,
            "maxPostNo": 4,
        }
        with patch("tongji_cli.yourtj.forum.public_api_get", return_value=(window, "https://f.yourtj.de/api/forum/posts/window?topicId=88&afterPostNo=3")):
            res = forum.topic_show(88, after=3, limit=10)
            self.assertEqual(res["status"], "ok")
            self.assertEqual(res["items"][0]["posts"][0]["post_no"], 4)

        # --markdown mode
        with patch("tongji_cli.yourtj.forum.public_markdown", return_value=("# 标题\n正文", "https://f.yourtj.de/p/posts/88.md")):
            res = forum.topic_show(88, markdown=True)
            self.assertEqual(res["status"], "ok")
            self.assertIn("# 标题", res["items"][0]["body"])

    def test_search_degradation_and_unavailable(self):
        with patch("tongji_cli.yourtj.forum.public_api_get", return_value=({"searchUnavailable": True}, "https://f.yourtj.de/api/forum/search?q=test")):
            res = forum.search("test")
            self.assertEqual(res["status"], "unverified")
            self.assertIn("searchUnavailable", res["detail"])

        partial_data = {
            "query": "高数",
            "scope": "all",
            "topics": [{"id": 1, "title": "高数复习", "url": "/p/post/1", "author": {"id": 1, "username": "u1"}}],
            "courses": [],
            "categories": [],
            "users": [],
            "total": 1,
            "coursesTotal": 0,
            "categoriesTotal": 0,
            "usersTotal": 0,
            "totalPages": 1,
            "pagination": {"page": 1, "hasNext": False},
            "failedScopes": ["courses"],
        }
        with patch("tongji_cli.yourtj.forum.public_api_get", return_value=(partial_data, "https://f.yourtj.de/api/forum/search?q=%E9%AB%98%E6%95%B0")):
            res = forum.search("高数")
            self.assertEqual(res["status"], "partial")
            self.assertEqual(res["failed_scopes"], ["courses"])
            self.assertEqual(len(res["items"]), 1)

        with self.assertRaises(QueryUnavailable):
            forum.search("a" * 101)

    def test_cli_public_routing_does_not_launch_browser(self):
        buf = io.StringIO()
        with patch.object(sys, "argv", ["tongji", "yourtj", "categories", "--json"]), \
             patch("tongji_cli.yourtj.forum.categories", return_value={"status": "ok", "items": [{"id": 1, "title": "综合"}]}), \
             patch("tongji_cli.cli.signed_in_queries", side_effect=AssertionError("public command must not open browser")), \
             redirect_stdout(buf):
            code = cli.main()
        self.assertEqual(code, 0)
        parsed = json.loads(buf.getvalue())
        self.assertEqual(parsed["yourtj"]["status"], "ok")
        self.assertEqual(parsed["yourtj"]["items"][0]["title"], "综合")


if __name__ == "__main__":
    unittest.main()
