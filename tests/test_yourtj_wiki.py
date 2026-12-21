import unittest
from unittest.mock import patch

from tongji_cli.common import QueryUnavailable
from tongji_cli.yourtj import wiki


class YourtjWikiTests(unittest.TestCase):
    def test_wiki_home_and_tree(self):
        home_data = {
            "namespaces": [
                {"name": "同济新手教程", "description": "入学与校园指南", "pageCount": 12, "updatedAt": "2026-10-01T00:00:00Z", "firstPagePath": "同济新手教程/index"}
            ],
            "recent": [
                {"pageId": 5, "path": "同济新手教程/校园网", "title": "校园网连接说明", "updatedAt": "2026-10-02T00:00:00Z"}
            ],
        }
        with patch("tongji_cli.yourtj.wiki.public_api_get", return_value=(home_data, "https://f.yourtj.de/api/wiki/home")):
            res = wiki.wiki_home()
        self.assertEqual(res["status"], "ok")
        self.assertEqual(len(res["items"]), 2)
        self.assertEqual(res["items"][0]["kind"], "namespace")
        self.assertEqual(res["items"][1]["kind"], "recent")

        tree_data = {
            "namespaces": [
                {
                    "name": "同济新手教程",
                    "label": "同济新手教程",
                    "nodes": [
                        {
                            "kind": "dir",
                            "path": "同济新手教程/网络",
                            "title": "网络",
                            "children": [
                                {"kind": "page", "pageId": 5, "path": "同济新手教程/网络/校园网", "title": "校园网"}
                            ],
                        }
                    ],
                }
            ]
        }
        with patch("tongji_cli.yourtj.wiki.public_api_get", return_value=(tree_data, "https://f.yourtj.de/api/wiki/tree")):
            res = wiki.wiki_tree(namespace="同济新手教程")
            self.assertEqual(res["status"], "ok")
            self.assertEqual(len(res["items"]), 2)
            self.assertEqual(res["items"][1]["depth"], 1)
            self.assertEqual(res["items"][1]["page_id"], 5)

            with self.assertRaises(QueryUnavailable):
                wiki.wiki_tree(namespace="不存在的空间")

    def test_wiki_search_unavailable_and_hits(self):
        with patch("tongji_cli.yourtj.wiki.public_api_get", return_value=({"searchUnavailable": True, "items": []}, "https://f.yourtj.de/api/wiki/search?q=net")):
            res = wiki.wiki_search("net")
            self.assertEqual(res["status"], "unverified")
            self.assertIn("searchUnavailable", res["detail"])

        hits_data = {
            "query": "校园网",
            "total": 1,
            "searchUnavailable": False,
            "items": [
                {
                    "namespace": "同济新手教程",
                    "path": "同济新手教程/校园网",
                    "title": "校园网使用指南",
                    "heading": "Wi-Fi 配置",
                    "snippet": "<mark>校园网</mark>认证步骤",
                    "hitType": "body",
                    "anchors": ["p-3"],
                }
            ],
        }
        with patch("tongji_cli.yourtj.wiki.public_api_get", return_value=(hits_data, "https://f.yourtj.de/api/wiki/search?q=wifi")):
            res = wiki.wiki_search("校园网", limit=5)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["items"][0]["snippet"], "校园网认证步骤")
        self.assertEqual(res["items"][0]["anchors"], ["p-3"])

    def test_wiki_show_normalizes_path_and_fetches_comments(self):
        seen_paths = []
        page_payload = {
            "component": "wiki.detail",
            "props": {
                "page": {
                    "id": 5,
                    "topicId": 777,
                    "namespace": "同济新手教程",
                    "path": "同济新手教程/index",
                    "title": "新手目录",
                    "content": "<h1>欢迎</h1><p>第一段正文</p><script>alert(1)</script>",
                    "toc": [{"text": "欢迎"}],
                    "updatedAt": "2026-10-01T00:00:00Z",
                    "viewCount": 50,
                    "likeCount": 4,
                    "postCount": 2,
                },
                "contributors": [{"username": "editor", "count": 3, "lastEditedAt": "2026-10-01T00:00:00Z"}],
            },
        }
        comments_window = {
            "posts": [
                {"id": 1, "postNo": 1, "content": "Wiki 主楼应被跳过", "author": {"id": 1, "username": "sys"}},
                {"id": 2, "postNo": 2, "content": "补充一条实用建议", "author": {"id": 9, "username": "stu"}},
            ],
            "hasAfter": False,
        }

        def fake_page(path, params=None):
            seen_paths.append(path)
            return page_payload, "https://f.yourtj.de" + path

        with patch("tongji_cli.yourtj.wiki.public_page_json", side_effect=fake_page), \
             patch("tongji_cli.yourtj.wiki.public_api_get", return_value=(comments_window, "https://f.yourtj.de/api/forum/posts/window")):
            res = wiki.wiki_show("/wiki/同济新手教程/index.md", comments=True)

        self.assertEqual(res["status"], "ok")
        self.assertTrue(seen_paths[0].startswith("/wiki/%E5%90%8C%E6%B5%8E"))
        rec = res["items"][0]
        self.assertEqual(rec["body"], "欢迎\n第一段正文")
        self.assertNotIn("alert", rec["body"])
        self.assertEqual(len(rec["comments"]), 1)
        self.assertEqual(rec["comments"][0]["body"], "补充一条实用建议")

        # Comments error degrades cleanly to partial
        with patch("tongji_cli.yourtj.wiki.public_page_json", side_effect=fake_page), \
             patch("tongji_cli.yourtj.wiki.public_api_get", side_effect=QueryUnavailable("评论暂不可用")):
            res = wiki.wiki_show("同济新手教程/index", comments=True)
        self.assertEqual(res["status"], "partial")
        self.assertEqual(res["items"][0]["title"], "新手目录")
        self.assertEqual(len(res["errors"]), 1)


if __name__ == "__main__":
    unittest.main()
