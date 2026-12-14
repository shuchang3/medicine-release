import unittest
from unittest.mock import patch

from flask import Flask
from blueprint.case_explore import case_explore_bp


class CaseExploreTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.register_blueprint(case_explore_bp)
        self.client = self.app.test_client()

    @patch("blueprint.case_explore.get_db_connection")
    def test_overview(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        summary = dict(total_cases=3, disease_count=2,
                       hospital_count=1, department_count=2)
        diseases = [dict(name="高血压", count=2), dict(name="感冒", count=1)]
        cursor.fetchone.return_value = summary
        cursor.fetchall.return_value = diseases

        response = self.client.get("/case-explore/overview")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["code"], 200)
        self.assertEqual(response.json["data"]["summary"], summary)
        self.assertEqual(response.json["data"]["diseases"], diseases)
        self.assertEqual(cursor.execute.call_count, 2)
        conn.close.assert_called_once()

    @patch("blueprint.case_explore.get_db_connection")
    def test_empty_database(self, connect):
        cursor = connect.return_value.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = dict(total_cases=0, disease_count=0,
                                            hospital_count=0, department_count=0)
        cursor.fetchall.return_value = []
        response = self.client.get("/case-explore/overview")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["data"]["summary"]["total_cases"], 0)
        self.assertEqual(response.json["data"]["diseases"], [])

    @patch("blueprint.case_explore.get_db_connection")
    def test_database_failure(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.execute.side_effect = RuntimeError("test database error")
        with self.assertLogs(self.app.logger, level="ERROR"):
            response = self.client.get("/case-explore/overview")
        self.assertEqual(response.status_code, 500)
        self.assertIsNone(response.json["data"])
        conn.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
