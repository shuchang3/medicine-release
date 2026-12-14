import unittest
from unittest.mock import patch

from flask import Flask
from blueprint.case_explore import (
    case_explore_bp, build_comparison_dimension, COMPARE_TOP_LIMIT,
)


class CaseComparisonTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.register_blueprint(case_explore_bp)
        self.client = self.app.test_client()

    def test_distribution_ranking_overlap_and_missing(self):
        result = build_comparison_dimension(
            [{"name": "医院甲", "count": 3}, {"name": "医院乙", "count": 2},
             {"name": None, "count": 1}],
            [{"name": "医院乙", "count": 4}, {"name": "医院丙", "count": 1},
             {"name": "", "count": 2}],
        )
        self.assertEqual(result["distinct_a"], 2)
        self.assertEqual(result["distinct_b"], 2)
        self.assertEqual(result["shared_count"], 1)
        self.assertEqual(result["known_a"], 5)
        self.assertEqual(result["known_b"], 5)
        self.assertEqual(result["missing_a"], 1)
        self.assertEqual(result["missing_b"], 2)
        self.assertEqual(result["category_count"], 3)
        self.assertEqual(result["rows"][0], {
            "name": "医院乙", "count_a": 2, "count_b": 4,
        })
        self.assertEqual(result["rows"][1]["count_b"], 0)

    def test_top_limit_does_not_truncate_summary(self):
        rows = [{"name": "医院%02d" % i, "count": i + 1} for i in range(25)]
        result = build_comparison_dimension(rows, rows)
        self.assertEqual(len(result["rows"]), COMPARE_TOP_LIMIT)
        self.assertEqual(result["distinct_a"], 25)
        self.assertEqual(result["shared_count"], 25)
        self.assertEqual(result["known_a"], sum(range(1, 26)))
        self.assertEqual(result["rows"][0]["name"], "医院24")

    def test_empty_and_missing_dimensions(self):
        result = build_comparison_dimension(
            [{"name": None, "count": 3}], [{"name": "  ", "count": 4}],
        )
        self.assertEqual(result["rows"], [])
        self.assertEqual(result["shared_count"], 0)
        self.assertEqual(result["missing_a"], 3)
        self.assertEqual(result["missing_b"], 4)

    @patch("blueprint.case_explore.get_db_connection")
    def test_compare_response_and_bound_parameters(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.side_effect = [{"count": 6}, {"count": 7}]
        cursor.fetchall.side_effect = [
            [{"name": "医院甲", "count": 5}, {"name": None, "count": 1}],
            [{"name": "医院甲", "count": 2}, {"name": "医院乙", "count": 5}],
            [{"name": "内科", "count": 6}],
            [{"name": "内科", "count": 4}, {"name": "骨科", "count": 3}],
        ]
        response = self.client.get("/case-explore/compare",
            query_string={"a": "感冒", "b": "胃炎"})
        self.assertEqual(response.status_code, 200)
        data = response.json["data"]
        self.assertEqual(data["a"], {"name": "感冒", "total": 6})
        self.assertEqual(data["b"], {"name": "胃炎", "total": 7})
        self.assertEqual(data["dimensions"]["hospital"]["shared_count"], 1)
        self.assertEqual(data["dimensions"]["department"]["known_b"], 7)
        calls = cursor.execute.call_args_list
        self.assertEqual(len(calls), 6)
        self.assertEqual([call.args[1] for call in calls],
                         [("感冒",), ("胃炎",)] * 3)
        self.assertIn("`docHospital`", calls[2].args[0])
        self.assertIn("`department`", calls[4].args[0])
        conn.close.assert_called_once()

    @patch("blueprint.case_explore.get_db_connection")
    def test_invalid_inputs_rejected_without_database(self, connect):
        for query in ({}, {"a": "感冒"}, {"a": "感冒", "b": " 感冒 "},
                      {"a": "A", "b": "a"}, {"a": "x" * 256, "b": "胃炎"}):
            with self.subTest(query=query):
                response = self.client.get("/case-explore/compare", query_string=query)
                self.assertEqual(response.status_code, 400)
        connect.assert_not_called()

    @patch("blueprint.case_explore.get_db_connection")
    def test_unknown_disease(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.side_effect = [{"count": 3}, {"count": 0}]
        response = self.client.get("/case-explore/compare",
            query_string={"a": "感冒", "b": "不存在"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(cursor.execute.call_count, 2)
        conn.close.assert_called_once()

    @patch("blueprint.case_explore.get_db_connection")
    def test_database_error_closes_connection(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.execute.side_effect = RuntimeError("database error")
        with self.assertLogs(self.app.logger, level="ERROR"):
            response = self.client.get("/case-explore/compare",
                query_string={"a": "感冒", "b": "胃炎"})
        self.assertEqual(response.status_code, 500)
        self.assertIsNone(response.json["data"])
        conn.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
