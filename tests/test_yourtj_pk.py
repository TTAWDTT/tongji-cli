import unittest
from unittest.mock import patch

from tongji_cli.common import QueryUnavailable
from tongji_cli.yourtj import pk


class YourtjPkTests(unittest.TestCase):
    def test_terms_and_dictionaries(self):
        def fake_get(path, params=None):
            if path == "/api/pk/calendars":
                return ([{"calendarId": 122, "calendarName": "2025-2026第二学期", "startDate": "2026-02-23", "endDate": "2026-07-05"}], "https://f.yourtj.de/api/pk/calendars")
            if path == "/api/pk/latest-update":
                return ("2026-03-01", "https://f.yourtj.de/api/pk/latest-update")
            if path == "/api/pk/campuses":
                return ([{"campusId": "1", "campusName": "四平路校区"}], "https://f.yourtj.de/api/pk/campuses")
            if path == "/api/pk/faculties":
                return ([{"facultyId": "010", "facultyName": "电子与信息工程学院"}], "https://f.yourtj.de/api/pk/faculties")
            if path == "/api/pk/section-times":
                return ({"sectionTimes": [{"section": 1, "start": "08:00", "end": "08:45"}], "maxRowsDefault": 11}, "https://f.yourtj.de/api/pk/section-times")
            raise AssertionError(path)

        with patch("tongji_cli.yourtj.pk.public_pk_get", side_effect=fake_get):
            t = pk.terms()
            self.assertEqual(t["status"], "ok")
            self.assertEqual(t["latest_update"], "2026-03-01")
            self.assertEqual(t["items"][0]["calendar_id"], 122)

            self.assertEqual(pk.campuses()["items"][0]["campus"], "四平路校区")
            self.assertEqual(pk.faculties()["items"][0]["faculty_id"], "010")
            self.assertEqual(pk.section_times()["items"][0]["start_time"], "08:00")

    def test_search_auto_resolves_term_and_requires_filter(self):
        with self.assertRaises(QueryUnavailable):
            pk.search()

        posted = {}

        def fake_post(path, body):
            posted["path"] = path
            posted["body"] = body
            return (
                {
                    "courses": [
                        {
                            "courseCode": "100234",
                            "courseName": "数据结构",
                            "facultyI18n": "软件学院",
                            "credit": 4,
                            "courseNature": ["必修"],
                            "campus": ["嘉定校区"],
                        }
                    ],
                    "sizeLimit": 100,
                },
                "https://f.yourtj.de/api/pk/course-search",
            )

        with patch("tongji_cli.yourtj.pk.public_pk_get", return_value=([{"calendarId": 122, "calendarName": "2025-2026-2"}], "https://f.yourtj.de/api/pk/calendars")), \
             patch("tongji_cli.yourtj.pk.public_pk_post", side_effect=fake_post):
            res = pk.search(name="数据结构", campus="嘉定校区")

        self.assertEqual(res["status"], "ok")
        self.assertEqual(posted["body"], {"calendarId": 122, "courseName": "数据结构", "campus": "嘉定校区"})
        self.assertEqual(res["items"][0]["code"], "100234")

    def test_slot_degraded_auxiliary_ready_false(self):
        # Empty + auxiliaryReady=False => unverified
        with patch("tongji_cli.yourtj.pk.public_pk_post", return_value=({"auxiliaryReady": False, "courses": []}, "https://f.yourtj.de/api/pk/courses-by-time")):
            res = pk.by_slot(day=1, section=2, term=122)
        self.assertEqual(res["status"], "unverified")
        self.assertFalse(res["auxiliary_ready"])

        # Non-empty + auxiliaryReady=False => partial
        with patch("tongji_cli.yourtj.pk.public_pk_post", return_value=({"auxiliaryReady": False, "courses": [{"courseCode": "A1", "courseName": "通识课"}]}, "https://f.yourtj.de/api/pk/courses-by-time")):
            res = pk.by_slot(day=1, section=2, term=122, include_all=True)
        self.assertEqual(res["status"], "partial")
        self.assertEqual(len(res["items"]), 1)

    def test_detail_with_reviews_and_partial_degradation(self):
        classes_data = [
            {
                "code": "10023401",
                "teachingClassId": 555,
                "campus": "嘉定校区",
                "teachingLanguage": "中文",
                "teachers": [{"teacherCode": "T01", "teacherName": "王老师"}],
                "arrangementInfo": [{"arrangementText": "周一 3-4节 济事楼417"}],
            }
        ]
        brief_data = {
            "courseId": 808,
            "courseName": "数据结构",
            "teacherName": "王老师",
            "ratingAvg": 4.7,
            "reviewCount": 9,
            "classes": [{"classCode": "10023401", "offeringId": 90, "teachers": ["王老师"], "ratingAvg": 4.7, "reviewCount": 9}],
        }
        with patch("tongji_cli.yourtj.pk.public_pk_post", return_value=(classes_data, "https://f.yourtj.de/api/pk/course-details")), \
             patch("tongji_cli.yourtj.pk.public_pk_get", return_value=(brief_data, "https://f.yourtj.de/api/pk/course-review-brief")):
            res = pk.detail("100234", term=122, with_reviews=True)
        self.assertEqual(res["status"], "ok")
        rec = res["items"][0]
        self.assertEqual(rec["classes"][0]["teachers"], ["王老师 (T01)"])
        self.assertEqual(rec["review_brief"]["course_id"], 808)

        with patch("tongji_cli.yourtj.pk.public_pk_post", return_value=(classes_data, "https://f.yourtj.de/api/pk/course-details")), \
             patch("tongji_cli.yourtj.pk.public_pk_get", side_effect=QueryUnavailable("brief unavailable")):
            res = pk.detail("100234", term=122, with_reviews=True)
        self.assertEqual(res["status"], "partial")
        self.assertEqual(len(res["items"][0]["classes"]), 1)
        self.assertEqual(len(res["errors"]), 1)


if __name__ == "__main__":
    unittest.main()
