import unittest
from unittest.mock import patch

from flask import Flask
from blueprint.case_explore import case_explore_bp


class CaseGraphTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.register_blueprint(case_explore_bp)
        self.client = self.app.test_client()

    @patch("blueprint.case_explore.get_db_connection")
    def test_graph_nodes_edges_and_bound_parameters(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"count": 60}
        cursor.fetchall.side_effect = [
            [{"name": "医院甲", "count": 12}, {"name": "同名节点", "count": 2}],
            [{"name": "同名节点", "count": 25}],
        ]
        response = self.client.get("/case-explore/graph",
                                   query_string={"disease": "感冒"})
        self.assertEqual(response.status_code, 200)
        data = response.json["data"]
        self.assertEqual(data["total_cases"], 60)
        self.assertEqual(len(data["nodes"]), 4)
        self.assertEqual(len(data["links"]), 3)
        self.assertEqual(len({n["id"] for n in data["nodes"]}), 4)
        self.assertEqual(data["links"][0]["count"], 12)
        for call in cursor.execute.call_args_list:
            self.assertEqual(call.args[1], ("感冒",))
        conn.close.assert_called_once()

    @patch("blueprint.case_explore.get_db_connection")
    def test_graph_no_related_entities(self, connect):
        cursor = connect.return_value.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"count": 2}
        cursor.fetchall.side_effect = [[], []]
        response = self.client.get("/case-explore/graph?disease=感冒")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json["data"]["nodes"]), 1)
        self.assertEqual(response.json["data"]["links"], [])

    @patch("blueprint.case_explore.get_db_connection")
    def test_unknown_disease(self, connect):
        cursor = connect.return_value.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"count": 0}
        response = self.client.get("/case-explore/graph?disease=不存在")
        self.assertEqual(response.status_code, 404)
        connect.return_value.close.assert_called_once()

    @patch("blueprint.case_explore.get_db_connection")
    def test_invalid_inputs(self, connect):
        self.assertEqual(self.client.get("/case-explore/graph").status_code, 400)
        self.assertEqual(self.client.get("/case-explore/graph/cases",
            query_string={"disease": "感冒", "kind": "invalid"}).status_code, 400)
        self.assertEqual(self.client.get("/case-explore/graph/cases",
            query_string={"disease": "感冒", "kind": "hospital"}).status_code, 400)
        connect.assert_not_called()

    @patch("blueprint.case_explore.get_db_connection")
    def test_node_case_filter_is_parameterized(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"count": 1}
        cursor.fetchall.return_value = [
            {"id": 8, "disease": "感冒", "hospital": "医院甲", "department": "内科"}
        ]
        response = self.client.get("/case-explore/graph/cases", query_string={
            "disease": "感冒", "kind": "hospital", "name": "医院甲",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["data"]["total"], 1)
        self.assertEqual(response.json["data"]["records"][0]["id"], 8)
        for call in cursor.execute.call_args_list:
            self.assertIn("TRIM(`docHospital`) = %s", call.args[0])
            self.assertEqual(call.args[1], ("感冒", "医院甲"))
        conn.close.assert_called_once()

    @patch("blueprint.case_explore.get_db_connection")
    def test_database_failure_closes_connection(self, connect):
        conn = connect.return_value
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.execute.side_effect = RuntimeError("test database error")
        with self.assertLogs(self.app.logger, level="ERROR"):
            response = self.client.get("/case-explore/graph?disease=感冒")
        self.assertEqual(response.status_code, 500)
        conn.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
