"""Pure business rules: no Flask, database, or UI dependencies."""
import csv
import io
import json
from abc import ABC, abstractmethod

GRAPH_DIMENSIONS = {
    "hospital": ("docHospital", "关联医院"),
    "department": ("department", "关联科室"),
}

GRAPH_LIMIT = 8

CASE_LIMIT = 20

SEARCH_FIELDS = {"disease": "type", "hospital": "docHospital", "department": "department"}

SEARCH_ORDERS = {"newest": "DESC", "oldest": "ASC"}

SEARCH_PAGE_SIZES = {10, 20, 50}

COMPARE_DIMENSIONS = {"hospital": "docHospital", "department": "department"}

COMPARE_TOP_LIMIT = 20

HISTORY_PAGE_SIZE = 15

EXPORT_LIMIT = 5000

HISTORY_KINDS = {"search", "graph", "compare"}


def build_search_where(keyword, filters):
    conditions = []
    params = []
    for key, field in SEARCH_FIELDS.items():
        if filters[key]:
            conditions.append(f"TRIM(`{field}`) = %s")
            params.append(filters[key])
    if keyword:
        # LOCATE treats percent and underscore as literal characters, not wildcards.
        conditions.append("""(
            LOCATE(%s, COALESCE(TRIM(`type`), '')) > 0
            OR LOCATE(%s, COALESCE(TRIM(docHospital), '')) > 0
            OR LOCATE(%s, COALESCE(TRIM(department), '')) > 0
            OR LOCATE(%s, CAST(id AS CHAR)) > 0
        )""")
        params.extend([keyword] * 4)
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    return where, params


def build_comparison_dimension(rows_a, rows_b):
    """Summarize two grouped distributions without treating missing names as entities."""
    def normalize(rows):
        known = {}
        missing = 0
        for row in rows:
            name = row["name"]
            count = int(row["count"])
            if name is None or not str(name).strip():
                missing += count
            else:
                name = str(name).strip()
                known[name] = known.get(name, 0) + count
        return known, missing

    a, missing_a = normalize(rows_a)
    b, missing_b = normalize(rows_b)
    names = set(a) | set(b)
    ranked = sorted(names, key=lambda name: (-(a.get(name, 0) + b.get(name, 0)), name))
    return {
        "distinct_a": len(a),
        "distinct_b": len(b),
        "shared_count": len(set(a) & set(b)),
        "known_a": sum(a.values()),
        "known_b": sum(b.values()),
        "missing_a": missing_a,
        "missing_b": missing_b,
        "category_count": len(names),
        "rows": [
            {"name": name, "count_a": a.get(name, 0), "count_b": b.get(name, 0)}
            for name in ranked[:COMPARE_TOP_LIMIT]
        ],
    }


def safe_csv_cell(value):
    """Escape spreadsheet formula-like values; preserve ordinary text."""
    if value is None:
        return ""
    text = str(value)
    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


class HistoryPlanStrategy(ABC):
    """Strategy interface for validating and normalizing saved exploration conditions."""

    @staticmethod
    def field(raw, key, max_length=255, default=""):
        value = raw.get(key, default)
        if not isinstance(value, str) or len(value.strip()) > max_length:
            raise ValueError("探索条件格式无效或过长")
        return value.strip()

    @abstractmethod
    def normalize(self, raw):
        """Return only the supported query conditions."""


class SearchPlanStrategy(HistoryPlanStrategy):
    def normalize(self, raw):
        result = {key: self.field(raw, key) for key in SEARCH_FIELDS}
        result["keyword"] = self.field(raw, "keyword", 100)
        result["order"] = self.field(raw, "order", 16, "newest")
        if result["order"] not in SEARCH_ORDERS:
            raise ValueError("无效的排序方式")
        return result


class GraphPlanStrategy(HistoryPlanStrategy):
    def normalize(self, raw):
        disease = self.field(raw, "disease")
        if not disease:
            raise ValueError("请选择疾病")
        return {"disease": disease}


class ComparisonPlanStrategy(HistoryPlanStrategy):
    def normalize(self, raw):
        a, b = self.field(raw, "a"), self.field(raw, "b")
        if not a or not b or a.casefold() == b.casefold():
            raise ValueError("请选择两种不同的疾病")
        dimension = self.field(raw, "dimension", 16, "hospital")
        measure = self.field(raw, "measure", 16, "count")
        top = raw.get("top", 10)
        if dimension not in COMPARE_DIMENSIONS or measure not in {"count", "percent"}:
            raise ValueError("无效的分析维度")
        if type(top) is not int or top not in {5, 10, 20}:
            raise ValueError("无效的展示数量")
        return {"a": a, "b": b, "dimension": dimension, "measure": measure, "top": top}


class HistoryPlanFactory:
    """Simple factory: select a concrete strategy using an explicit whitelist."""
    _strategies = {
        "search": SearchPlanStrategy,
        "graph": GraphPlanStrategy,
        "compare": ComparisonPlanStrategy,
    }

    @classmethod
    def create(cls, kind):
        if not isinstance(kind, str) or kind not in cls._strategies:
            raise ValueError("无效的探索类型或条件")
        return cls._strategies[kind]()


def normalize_history_params(kind, raw):
    if not isinstance(raw, dict):
        raise ValueError("无效的探索类型或条件")
    return HistoryPlanFactory.create(kind).normalize(raw)


def build_relation_graph(disease, total, groups):
    """Build stable graph IDs and weighted edges from grouped case records."""
    nodes = [dict(id="disease", name=disease, kind="disease", count=total)]
    links = []
    for kind, rows in groups.items():
        for index, row in enumerate(rows):
            node_id = f"{kind}:{index}"
            count = int(row["count"])
            nodes.append(dict(id=node_id, name=row["name"], kind=kind, count=count))
            links.append(dict(source="disease", target=node_id, count=count))
    return dict(disease=disease, total_cases=total, nodes=nodes, links=links,
                limit_per_dimension=GRAPH_LIMIT)


def serialize_search_csv(records):
    """Encode case metadata using the same BOM and formula escaping as Phase 5."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["病例编号", "疾病类别", "关联医院", "关联科室"])
    for row in records:
        writer.writerow([safe_csv_cell(row[key]) for key in
                         ("id", "disease", "hospital", "department")])
    return output.getvalue().encode("utf-8-sig")


def history_item(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "kind": row["kind"],
        "params": normalize_history_params(row["kind"], json.loads(row["params_json"])),
        "created_at": row["created_at"].isoformat(sep=" ", timespec="seconds"),
    }
