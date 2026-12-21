import unittest
from unittest.mock import patch

from tongji_cli.cli import arguments
from tongji_cli.common import QueryUnavailable
from tongji_cli.jw.commands import run


ROW = {"课程名称": "示例导论", "新课程序号": "ABC123401", "课程序号": "00000101",
       "教师": "甲(12345)乙(99999)", "上课时间": "星期一 3-4节 [2-16双],星期三 5节 [1, 5, 7]"}
CARD = {"id": 42, "title": "示例导论", "aliases": ["ABC123401"], "instructors": ["乙", "甲"],
        "rating_avg": 4.5, "review_count": 2, "url": "https://f.yourtj.de/courses/42"}


def query(*options, rows=(ROW,)):
    with patch("sys.argv", ["tongji", "jw", "courses", "--term", "2025-2026第2学期", *options]):
        args = arguments()
    with patch("tongji_cli.jw.records.records", return_value=list(rows)) as read:
        output = run(args, None, None)
        read.assert_called_once_with(None, "courses", requested_term="2025-2026第2学期")
        return output


@patch("tongji_cli.yourtj.courses.courses")
class PlanningTests(unittest.TestCase):
    def test_offline(self, search):
        self.assertEqual(query(), [ROW])
        result = query("--check-slot", "星期一 4-5节 [1-8单],星期三 4-6节 [5-6]")
        self.assertEqual(result["items"][0]["冲突时段"], ["星期三 第5周 第5节"])
        self.assertEqual(query("--check-slot", "星期一 3节 [1-15单]")["items"][0]["冲突时段"], [])
        search.assert_not_called()

    def test_unknown_is_not_free(self, search):
        result = query("--check-slot", "星期一 1节 [1]", rows=[dict(ROW, 上课时间=None)])
        self.assertEqual(result["status"], "partial")
        self.assertIsNone(result["items"][0]["冲突时段"])
        for bad in ("周一", "星期一 4-2节 [1]", "星期二 1节 [4-1]"):
            with self.assertRaises(QueryUnavailable):
                query("--check-slot", bad)

    def test_exact_match(self, search):
        search.return_value = {"items": [dict(CARD, instructors=["甲"]), CARD]}
        result = query("--with-reviews")
        search.assert_called_once_with(keyword="ABC123401", size=50)
        self.assertEqual(result["items"][0]["review_brief"]["course_id"], 42)
        self.assertNotIn("review_brief", ROW)

    def test_uncertain(self, search):
        for hits in ([CARD, dict(CARD, id=43)], [dict(CARD, aliases=[])], [dict(CARD, title="另一门课")], []):
            search.return_value = {"items": hits}
            result = query("--with-reviews")
            self.assertEqual(result["status"], "partial")
            self.assertNotIn("review_brief", result["items"][0])

    def test_preserve_rows_on_outage(self, search):
        search.side_effect = QueryUnavailable("HTTP 429")
        result = query("--with-reviews", rows=[ROW, dict(ROW, 新课程序号="XYZ123401")])
        self.assertEqual(result["status"], "partial")
        self.assertEqual(len(result["items"]), 2)
        search.assert_called_once()

    def test_combined_legacy_code_and_zero_reviews(self, search):
        row = dict(ROW, 新课程序号=None, 教师="甲（12345）", 上课时间="星期天 1-2节 [1-3单]")
        search.return_value = {"items": [dict(CARD, aliases=["00000101"], instructors=["甲"],
                                             review_count=0, rating_avg=0)]}
        result = query("--with-reviews", "--check-slot", "星期日 2节 [1, 2]", rows=[row])
        self.assertEqual(result["status"], "ok")
        search.assert_called_once_with(keyword="00000101", size=50)
        self.assertEqual(result["items"][0]["冲突时段"], ["星期日 第1周 第2节"])
        self.assertIsNone(result["items"][0]["review_brief"]["rating_avg"])

    def test_missing_code_does_not_send_other_fields(self, search):
        result = query("--with-reviews", rows=[dict(ROW, 新课程序号=None, 课程序号=None)])
        self.assertEqual(result["status"], "partial")
        search.assert_not_called()
