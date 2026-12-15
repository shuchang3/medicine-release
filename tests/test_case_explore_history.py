import csv
import io
import json
import unittest
from datetime import datetime
from unittest.mock import patch

from flask import Flask
from blueprint.case_explore import case_explore_bp, normalize_history_params, safe_csv_cell, EXPORT_LIMIT


class CaseHistoryTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.register_blueprint(case_explore_bp)
        self.client = self.app.test_client()

    def test_normalize_only_supported_parameters(self):
        self.assertEqual(normalize_history_params("graph", {"disease": " 感冒 ", "extra": 123}),
                         {"disease": "感冒"})
        self.assertEqual(normalize_history_params("compare", {"a": "感冒", "b": "胃炎",
                         "dimension": "department", "measure": "percent", "top": 5}),
                         {"a": "感冒", "b": "胃炎", "dimension": "department",
                          "measure": "percent", "top": 5})
        self.assertEqual(normalize_history_params("search", {"keyword": "骨科"})["order"], "newest")
        with self.assertRaises(ValueError):
            normalize_history_params("compare", {"a": "感冒", "b": " 感冒 "})
        with self.assertRaises(ValueError):
            normalize_history_params("search", {"keyword": ["invalid"]})
        with self.assertRaises(ValueError):
            normalize_history_params("compare", {"a": "A", "b": "B", "top": True})

    @patch("blueprint.case_explore.get_db_connection")
    def test_save_persists_validated_plan(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.lastrowid = 9
        response = self.client.post("/case-explore/history", json={
            "title": " 我的方案 ", "kind": "search",
            "params": {"disease": "感冒", "order": "oldest", "records": ["ignored"]}
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["data"]["id"], 9)
        query, values = cursor.execute.call_args.args
        self.assertIn("INSERT INTO case_explore_history", query)
        self.assertEqual(values[:2], ("我的方案", "search"))
        saved = json.loads(values[2])
        self.assertEqual(saved["disease"], "感冒")
        self.assertEqual(saved["order"], "oldest")
        self.assertNotIn("records", saved)
        conn.commit.assert_called_once()
        conn.close.assert_called_once()

    @patch("blueprint.case_explore.get_db_connection")
    def test_invalid_payload_does_not_write(self, connect):
        for payload in [[], {"title": "", "kind": "graph", "params": {}},
                        {"title": "a", "kind": [], "params": {}},
                        {"title": "a", "kind": "graph", "params": {"disease": 1}},
                        {"title": "a", "kind": "compare", "params": {"a": "A", "b": "A"}}]:
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post("/case-explore/history", json=payload).status_code, 400)
        connect.assert_not_called()

    @patch("blueprint.case_explore.get_db_connection")
    def test_list_and_restore_data(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"count": 1}
        cursor.fetchall.return_value = [{"id": 9, "title": "图谱方案", "kind": "graph",
            "params_json": json.dumps({"disease": "感冒"}), "created_at": datetime(2026, 1, 1, 12)}]
        response = self.client.get("/case-explore/history?page=9")
        self.assertEqual(response.status_code, 200)
        data = response.json["data"]
        self.assertEqual(data["page"], 1)
        self.assertEqual(data["records"][0]["params"], {"disease": "感冒"})
        self.assertEqual(data["records"][0]["created_at"], "2026-01-01 12:00:00")
        self.assertEqual(cursor.execute.call_args.args[1], (15, 0))
        conn.close.assert_called_once()

    @patch("blueprint.case_explore.get_db_connection")
    def test_delete_only_history_table(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.rowcount = 1
        response = self.client.delete("/case-explore/history/9")
        self.assertEqual(response.status_code, 200)
        cursor.execute.assert_called_once_with("DELETE FROM case_explore_history WHERE id = %s", (9,))
        conn.commit.assert_called_once()
        conn.close.assert_called_once()

    @patch("blueprint.case_explore.get_db_connection")
    def test_missing_history_record(self, connect):
        connect.return_value.cursor.return_value.__enter__.return_value.rowcount = 0
        response = self.client.delete("/case-explore/history/99")
        self.assertEqual(response.status_code, 404)

    @patch("blueprint.case_explore.get_db_connection")
    def test_save_failure_rolls_back(self, connect):
        conn = connect.return_value
        conn.cursor.return_value.__enter__.return_value.execute.side_effect = RuntimeError("DB error")
        with self.assertLogs(self.app.logger, level="ERROR"):
            response = self.client.post("/case-explore/history", json={
                "title": "方案", "kind": "graph", "params": {"disease": "感冒"}
            })
        self.assertEqual(response.status_code, 500)
        conn.rollback.assert_called_once()
        conn.close.assert_called_once()

    @patch("blueprint.case_explore.get_db_connection")
    def test_csv_export_uses_all_filters_and_escapes_formulas(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = [
            {"id": 1, "disease": "感冒", "hospital": "=1+1", "department": "内科"}
        ]
        response = self.client.get("/case-explore/search/export", query_string={
            "disease": "感冒", "keyword": "内科", "order": "oldest"
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.startswith(bytes([239, 187, 191])))
        rows = list(csv.reader(io.StringIO(response.data.decode("utf-8-sig"))))
        self.assertEqual(rows[1], ["1", "感冒", "'=1+1", "内科"])
        query, params = cursor.execute.call_args.args
        self.assertIn("ORDER BY id ASC", query)
        self.assertEqual(params, ("感冒",) + ("内科",) * 4 + (EXPORT_LIMIT + 1,))
        conn.close.assert_called_once()

    @patch("blueprint.case_explore.get_db_connection")
    def test_csv_export_refuses_silent_truncation(self, connect):
        cursor = connect.return_value.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = [None] * (EXPORT_LIMIT + 1)
        self.assertEqual(self.client.get("/case-explore/search/export").status_code, 400)

    def test_csv_cell_safety(self):
        for value in ("=1+1", " +1", "-1", "@SUM(1)", "\tformula"):
            self.assertEqual(safe_csv_cell(value), "'" + value)
        self.assertEqual(safe_csv_cell(None), "")
        self.assertEqual(safe_csv_cell("普通内科"), "普通内科")


if __name__ == "__main__":
    unittest.main()
