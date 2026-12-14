import unittest
from unittest.mock import patch

from flask import Flask
from blueprint.case_explore import case_explore_bp


class CaseSearchTests(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.register_blueprint(case_explore_bp)
        self.client = app.test_client()
        self.app = app

    @patch("blueprint.case_explore.get_db_connection")
    def test_filter_options(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchall.side_effect = [[{"name": "医院甲"}], [{"name": "内科"}]]
        response = self.client.get("/case-explore/search/options")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["data"], {
            "hospital": ["医院甲"], "department": ["内科"]
        })
        conn.close.assert_called_once()

    @patch("blueprint.case_explore.get_db_connection")
    def test_default_query(self, connect):
        cursor = connect.return_value.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"count": 344}
        cursor.fetchall.return_value = [{"id": 344, "disease": "感冒"}]
        response = self.client.get("/case-explore/search")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["data"]["total"], 344)
        self.assertEqual(response.json["data"]["page"], 1)
        self.assertEqual(response.json["data"]["records"][0]["id"], 344)
        self.assertEqual(cursor.execute.call_args_list[1].args[1], (10, 0))
        self.assertIn("ORDER BY id DESC", cursor.execute.call_args_list[1].args[0])

    @patch("blueprint.case_explore.get_db_connection")
    def test_combined_query_and_pagination(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"count": 32}
        cursor.fetchall.return_value = []
        response = self.client.get("/case-explore/search", query_string={
            "disease": "感冒", "hospital": "医院甲", "department": "内科",
            "keyword": "甲", "page": 2, "page_size": 20, "order": "oldest"
        })
        self.assertEqual(response.status_code, 200)
        calls = cursor.execute.call_args_list
        params = ("感冒", "医院甲", "内科") + ("甲",) * 4
        self.assertEqual(calls[0].args[1], params)
        self.assertEqual(calls[1].args[1], params + (20, 20))
        self.assertIn("TRIM(`docHospital`) = %s", calls[0].args[0])
        self.assertIn("TRIM(`department`) = %s", calls[0].args[0])
        self.assertIn("ORDER BY id ASC", calls[1].args[0])
        conn.close.assert_called_once()

    @patch("blueprint.case_explore.get_db_connection")
    def test_keyword_is_bound_not_interpolated(self, connect):
        cursor = connect.return_value.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"count": 0}
        cursor.fetchall.return_value = []
        keyword = "' OR 1=1 -- %_"
        response = self.client.get("/case-explore/search", query_string={"keyword": keyword})
        self.assertEqual(response.status_code, 200)
        for call in cursor.execute.call_args_list:
            self.assertNotIn(keyword, call.args[0])
            self.assertEqual(call.args[1][:4], (keyword,) * 4)

    @patch("blueprint.case_explore.get_db_connection")
    def test_empty_results_and_out_of_range_page(self, connect):
        cursor = connect.return_value.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"count": 0}
        cursor.fetchall.return_value = []
        response = self.client.get("/case-explore/search?page=10")
        self.assertEqual(response.json["data"]["page"], 1)
        self.assertEqual(response.json["data"]["records"], [])
        cursor.fetchone.return_value = {"count": 21}
        response = self.client.get("/case-explore/search?page=10")
        self.assertEqual(response.json["data"]["page"], 3)
        self.assertEqual(cursor.execute.call_args.args[1], (10, 20))

    @patch("blueprint.case_explore.get_db_connection")
    def test_bad_parameters_rejected_before_database_access(self, connect):
        for query in [
            {"page": "abc"}, {"page": 0}, {"page": 100001},
            {"page_size": 1000}, {"order": "DROP TABLE"},
            {"keyword": "x" * 101}, {"hospital": "x" * 256}
        ]:
            with self.subTest(query=query):
                self.assertEqual(self.client.get("/case-explore/search",
                    query_string=query).status_code, 400)
        connect.assert_not_called()

    @patch("blueprint.case_explore.get_db_connection")
    def test_database_failure(self, connect):
        conn = connect.return_value
        conn.cursor.return_value.__enter__.return_value.execute.side_effect = RuntimeError("DB error")
        with self.assertLogs(self.app.logger, level="ERROR"):
            response = self.client.get("/case-explore/search")
        self.assertEqual(response.status_code, 500)
        conn.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
