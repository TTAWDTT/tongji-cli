import unittest
from unittest.mock import patch

from tongji_cli.common import QueryUnavailable
from tongji_cli.yourtj import courses


class YourtjCoursesTests(unittest.TestCase):
    def test_courses_list_multi_filters_and_credit(self):
        captured = {}

        def fake_get(path, params=None):
            captured["path"] = path
            captured["params"] = params
            return (
                {
                    "list": [
                        {
                            "id": 101,
                            "primaryCode": "MATH101",
                            "name": "高等数学A",
                            "department": "数学科学学院",
                            "creditX10": 55,
                            "teacherName": "张老师",
                            "instructors": ["张老师"],
                            "recentTerms": ["2025-2026-1"],
                            "ratingAvg": 4.666,
                            "reviewCount": 12,
                            "aliases": ["高数A"],
                        }
                    ],
                    "page": 1,
                    "size": 10,
                    "total": 1,
                    "hasNext": False,
                },
                "https://f.yourtj.de/api/forum/courses?keyword=高数",
            )

        with patch("tongji_cli.yourtj.courses.public_api_get", side_effect=fake_get):
            res = courses.courses(
                keyword="高数",
                departments=["数学科学学院", "物理学院"],
                terms=["2025-2026-1"],
                campuses=["四平"],
                instructors=["张老师"],
                with_reviews=True,
                sort="rating",
                size=10,
            )

        self.assertEqual(captured["path"], "/api/forum/courses")
        self.assertIn(("department", "数学科学学院"), captured["params"])
        self.assertIn(("department", "物理学院"), captured["params"])
        self.assertIn(("onlyWithReviews", "true"), captured["params"])
        self.assertIn(("sortBy", "rating"), captured["params"])
        self.assertEqual(res["status"], "ok")
        item = res["items"][0]
        self.assertEqual(item["credit"], 5.5)
        self.assertEqual(item["rating_avg"], 4.67)
        self.assertEqual(item["url"], "https://f.yourtj.de/courses/101")

    def test_course_show_uses_check_true_and_aggregates(self):
        calls = []

        def fake_get(path, params=None):
            calls.append((path, params))
            if path == "/api/forum/courses/101":
                return (
                    {
                        "id": 101,
                        "primaryCode": "MATH101",
                        "name": "高等数学A",
                        "department": "数学科学学院",
                        "creditX10": 50,
                        "teacherName": "张老师",
                        "reviewScope": "teacher",
                        "ratingAvg": 4.5,
                        "reviewCount": 8,
                        "ratingDistribution": [0, 0, 1, 2, 5],
                        "offerings": [
                            {
                                "id": 9001,
                                "termCode": "2025-2026-1",
                                "termName": "2025-2026第一学期",
                                "campus": "四平路校区",
                                "classCode": "MATH10101",
                                "instructors": ["张老师"],
                                "ratingAvg": 4.5,
                                "reviewCount": 8,
                            }
                        ],
                    },
                    "https://f.yourtj.de/api/forum/courses/101",
                )
            if path == "/api/forum/courses/101/related":
                return (
                    {
                        "teacherOtherCourses": [{"id": 102, "primaryCode": "MATH201", "name": "线性代数", "department": "数学科学学院", "ratingAvg": 4.8, "ratingCount": 5, "reviewCount": 5}],
                        "sameCourseOtherTeachers": [{"id": 103, "primaryCode": "MATH101", "name": "高等数学A", "department": "数学科学学院", "teacherName": "李老师", "ratingAvg": 4.2, "ratingCount": 3, "reviewCount": 3}],
                    },
                    "https://f.yourtj.de/api/forum/courses/101/related",
                )
            if path == "/api/forum/courses/101/summary":
                self.assertEqual(params, {"check": True})
                return (
                    {
                        "status": "cached",
                        "summary": {
                            "consensus": "节奏紧凑但给分清晰",
                            "keywords": ["板书清晰", "作业适量"],
                            "pros": ["逻辑严密"],
                            "cons": ["点名较多"],
                        },
                        "generatedAt": "2026-10-01T00:00:00Z",
                        "model": "summary-model",
                    },
                    "https://f.yourtj.de/api/forum/courses/101/summary?check=true",
                )
            raise AssertionError(f"unexpected path: {path}")

        with patch("tongji_cli.yourtj.courses.public_api_get", side_effect=fake_get):
            res = courses.course_show(101)

        self.assertEqual(res["status"], "ok")
        self.assertIn(("/api/forum/courses/101/summary", {"check": True}), calls)
        rec = res["items"][0]
        self.assertEqual(rec["rating_distribution"]["5星"], 5)
        self.assertEqual(rec["ai_summary_status"], "cached")
        self.assertEqual(rec["ai_summary"]["consensus"], "节奏紧凑但给分清晰")
        self.assertEqual(len(rec["teacher_other_courses"]), 1)
        self.assertEqual(len(rec["same_course_other_teachers"]), 1)

    def test_course_show_degrades_to_partial_when_subsource_fails(self):
        def fake_get(path, params=None):
            if path == "/api/forum/courses/101":
                return (
                    {"id": 101, "primaryCode": "MATH101", "name": "高等数学A", "department": "数学科学学院", "creditX10": 50, "offerings": []},
                    "https://f.yourtj.de/api/forum/courses/101",
                )
            raise QueryUnavailable("暂时不可用")

        with patch("tongji_cli.yourtj.courses.public_api_get", side_effect=fake_get):
            res = courses.course_show(101)

        self.assertEqual(res["status"], "partial")
        self.assertEqual(res["items"][0]["id"], 101)
        self.assertEqual(len(res["errors"]), 2)

    def test_course_reviews_preserves_anonymous_and_legacy_labels(self):
        payload = {
            "list": [
                {
                    "id": 701,
                    "offeringId": 9001,
                    "rating": 5,
                    "content": "讲课很细致",
                    "author": {"kind": "anonymous", "label": "匿名同学"},
                    "helpfulCount": 3,
                    "dislikeCount": 0,
                    "createdAt": "2026-09-10T10:00:00Z",
                },
                {
                    "id": 702,
                    "offeringId": 9001,
                    "rating": None,
                    "content": "",
                    "contentHtml": "<p>历史导入评价</p>",
                    "author": {"kind": "legacy", "label": "历史课评"},
                    "helpfulCount": 1,
                    "dislikeCount": 0,
                    "createdAt": "2024-06-01T00:00:00Z",
                },
            ],
            "total": 2,
            "nextCursor": "cur-2",
        }
        with patch("tongji_cli.yourtj.courses.public_api_get", return_value=(payload, "https://f.yourtj.de/api/forum/courses/101/reviews")):
            res = courses.course_reviews(101, offering_id=9001, limit=10)

        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["next_cursor"], "cur-2")
        self.assertEqual(res["items"][0]["author"], "匿名同学")
        self.assertEqual(res["items"][0]["author_kind"], "anonymous")
        self.assertEqual(res["items"][1]["author"], "历史课评")
        self.assertIsNone(res["items"][1]["rating"])
        self.assertEqual(res["items"][1]["body"], "历史导入评价")


if __name__ == "__main__":
    unittest.main()
