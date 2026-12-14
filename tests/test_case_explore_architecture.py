"""Layer-level tests using pure functions, mocks and a synthetic SQLite adapter."""
import csv
import io
import sqlite3
import unittest
from unittest.mock import Mock, MagicMock

from case_exploration.domain import (
    HistoryPlanFactory, SearchPlanStrategy, GraphPlanStrategy,
    ComparisonPlanStrategy, normalize_history_params, build_relation_graph,
    build_comparison_dimension, build_search_where, safe_csv_cell,
)
from case_exploration.repository import CaseExplorationRepository
from case_exploration.service import CaseExplorationService, ExportLimitError
from case_exploration.domain import EXPORT_LIMIT


class DomainTests(unittest.TestCase):
    def test_factory_selects_real_strategy_objects(self):
        self.assertIsInstance(HistoryPlanFactory.create("search"), SearchPlanStrategy)
        self.assertIsInstance(HistoryPlanFactory.create("graph"), GraphPlanStrategy)
        self.assertIsInstance(HistoryPlanFactory.create("compare"), ComparisonPlanStrategy)

    def test_factory_rejects_unknown_types(self):
        for kind in ("unknown", [], None):
            with self.subTest(kind=kind):
                with self.assertRaises(ValueError):
                    HistoryPlanFactory.create(kind)

    def test_strategies_keep_only_supported_parameters(self):
        self.assertEqual(normalize_history_params("graph", {
            "disease": " 感冒 ", "records": ["not saved"],
        }), {"disease": "感冒"})
        self.assertEqual(normalize_history_params("search", {"order": "oldest"})["order"], "oldest")
        self.assertEqual(normalize_history_params("compare", {
            "a": "A", "b": "B", "dimension": "department", "top": 5,
        })["top"], 5)

    def test_strategy_validation(self):
        for kind, raw in (
            ("search", {"order": "invalid"}),
            ("graph", {"disease": ""}),
            ("compare", {"a": "A", "b": "a"}),
            ("compare", {"a": "A", "b": "B", "top": True}),
        ):
            with self.subTest(kind=kind, raw=raw):
                with self.assertRaises(ValueError):
                    normalize_history_params(kind, raw)

    def test_search_predicate_binds_untrusted_values(self):
        keyword = "' OR 1=1 -- %_"
        where, params = build_search_where(keyword, {
            "disease": "感冒", "hospital": "", "department": "",
        })
        self.assertNotIn(keyword, where)
        self.assertEqual(params, ["感冒"] + [keyword] * 4)

    def test_graph_distinguishes_same_name_entities(self):
        graph = build_relation_graph("感冒", 5, {
            "hospital": [{"name": "同名", "count": 2}],
            "department": [{"name": "同名", "count": 3}],
        })
        self.assertEqual([n["id"] for n in graph["nodes"]],
                         ["disease", "hospital:0", "department:0"])
        self.assertEqual([link["count"] for link in graph["links"]], [2, 3])

    def test_comparison_handles_missing_and_overlapping_values(self):
        result = build_comparison_dimension(
            [{"name": "H1", "count": 2}, {"name": None, "count": 1}],
            [{"name": "H1", "count": 1}, {"name": "H2", "count": 2}],
        )
        self.assertEqual(result["shared_count"], 1)
        self.assertEqual(result["missing_a"], 1)
        self.assertEqual(result["distinct_b"], 2)
        self.assertEqual(result["rows"][0]["name"], "H1")

    def test_csv_formula_escaping(self):
        self.assertEqual(safe_csv_cell("=1+1"), "'=1+1")
        self.assertEqual(safe_csv_cell(" +1"), "' +1")
        self.assertEqual(safe_csv_cell(None), "")


class ServiceTests(unittest.TestCase):
    def test_service_has_no_http_or_database_dependency(self):
        repo = Mock()
        repo.graph_data.return_value = (2, {"hospital": [], "department": []})
        result = CaseExplorationService(repo).graph("感冒")
        self.assertEqual(result["total_cases"], 2)
        self.assertEqual(len(result["nodes"]), 1)
        repo.graph_data.assert_called_once_with("感冒")

    def test_invalid_saved_plan_is_rejected_before_repository(self):
        repo = Mock()
        with self.assertRaises(ValueError):
            CaseExplorationService(repo).save_history("方案", "graph", {"disease": ""})
        repo.save_history.assert_not_called()

    def test_export_limit_is_not_silently_truncated(self):
        repo = Mock()
        repo.export_records.return_value = [None] * (EXPORT_LIMIT + 1)
        with self.assertRaises(ExportLimitError):
            CaseExplorationService(repo).export_search({})

    def test_repository_rolls_back_failed_write(self):
        connection = MagicMock()
        connection.cursor.return_value.__enter__.return_value.execute.side_effect = RuntimeError("DB error")
        repository = CaseExplorationRepository(lambda: connection, object())
        with self.assertRaises(RuntimeError):
            repository.save_history("测试", "graph", {"disease": "感冒"})
        connection.commit.assert_not_called()
        connection.rollback.assert_called_once()
        connection.close.assert_called_once()

    def test_repository_closes_failed_read(self):
        connection = MagicMock()
        connection.cursor.return_value.__enter__.return_value.execute.side_effect = RuntimeError("DB error")
        repository = CaseExplorationRepository(lambda: connection, object())
        with self.assertRaises(RuntimeError):
            repository.overview()
        connection.close.assert_called_once()
        connection.commit.assert_not_called()


class SQLiteCursor:
    def __init__(self, database):
        self.cursor = database.cursor()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.cursor.close()

    def execute(self, query, params=()):
        return self.cursor.execute(query.replace("%s", "?"), params)

    def fetchone(self):
        return dict(self.cursor.fetchone())

    def fetchall(self):
        return [dict(row) for row in self.cursor.fetchall()]

    @property
    def lastrowid(self):
        return self.cursor.lastrowid

    @property
    def rowcount(self):
        return self.cursor.rowcount


class SQLiteConnection:
    """A test-only adapter, not a supported production database backend."""
    def __init__(self, database):
        self.database = database

    def cursor(self, cursor_type=None):
        return SQLiteCursor(self.database)

    def commit(self):
        self.database.commit()

    def rollback(self):
        self.database.rollback()

    def close(self):
        # The test fixture owns the shared in-memory database.
        pass


class SyntheticIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.database = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
        self.database.row_factory = sqlite3.Row
        self.database.create_function("LOCATE", 2, lambda needle, text: str(text or "").find(needle) + 1)
        self.database.execute("""
            CREATE TABLE cases (
                id INTEGER PRIMARY KEY, type TEXT, docHospital TEXT, department TEXT
            )
        """)
        self.database.executemany("INSERT INTO cases VALUES (?, ?, ?, ?)", [
            (1, "感冒", "H1", "内科"),
            (2, "感冒", "H1", "呼吸内科"),
            (3, "胃炎", "H1", "内科"),
            (4, "胃炎", "H2", "消化内科"),
            (5, "胃炎", None, "内科"),
        ])
        self.database.execute("""
            CREATE TABLE case_explore_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, kind TEXT,
                params_json TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self.database.commit()
        self.service = CaseExplorationService(
            CaseExplorationRepository(lambda: SQLiteConnection(self.database), object())
        )

    def tearDown(self):
        self.database.close()

    def test_overview_graph_and_node_search(self):
        overview = self.service.overview()
        self.assertEqual(overview["summary"]["total_cases"], 5)
        self.assertEqual(overview["summary"]["disease_count"], 2)
        graph = self.service.graph("感冒")
        self.assertEqual(graph["total_cases"], 2)
        self.assertEqual(self.service.graph_cases("感冒", "hospital", "H1")["total"], 2)
        self.assertIsNone(self.service.graph("不存在"))

    def test_search_options_filter_and_compare(self):
        self.assertEqual(self.service.search_options()["hospital"], ["H1", "H2"])
        result = self.service.search("内科", {
            "disease": "胃炎", "hospital": "", "department": "",
        }, "oldest", 1, 10)
        self.assertEqual(result["total"], 3)
        self.assertEqual([r["id"] for r in result["records"]], [3, 4, 5])
        compare = self.service.compare("感冒", "胃炎")
        self.assertEqual(compare["a"]["total"], 2)
        self.assertEqual(compare["b"]["total"], 3)
        self.assertEqual(compare["dimensions"]["hospital"]["shared_count"], 1)
        self.assertEqual(compare["dimensions"]["hospital"]["missing_b"], 1)

    def test_save_restore_export_delete_preserves_case_records(self):
        item = self.service.save_history("示例方案", "search", {
            "disease": "感冒", "order": "oldest",
        })
        history = self.service.list_history(1)
        self.assertEqual(history["total"], 1)
        self.assertEqual(history["records"][0]["id"], item)
        data = self.service.export_search(history["records"][0]["params"])
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
        self.assertEqual([row[0] for row in rows[1:]], ["1", "2"])
        self.assertEqual(self.service.delete_history(item), 1)
        self.assertEqual(self.service.list_history(1)["total"], 0)
        self.assertEqual(self.service.overview()["summary"]["total_cases"], 5)


if __name__ == "__main__":
    unittest.main()
