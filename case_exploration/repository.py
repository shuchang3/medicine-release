"""Repository layer. All database I/O is isolated here."""
import json
from contextlib import contextmanager

from .domain import (
    GRAPH_DIMENSIONS, GRAPH_LIMIT, CASE_LIMIT, SEARCH_FIELDS, SEARCH_ORDERS,
    COMPARE_DIMENSIONS, HISTORY_PAGE_SIZE, EXPORT_LIMIT, build_search_where,
)


class CaseExplorationRepository:
    def __init__(self, connection_factory, cursor_type):
        self.connection_factory = connection_factory
        self.cursor_type = cursor_type

    @contextmanager
    def _cursor(self, write=False):
        """One connection per operation; writes commit or roll back; always close."""
        conn = self.connection_factory()
        try:
            with conn.cursor(self.cursor_type) as cursor:
                yield cursor
            if write:
                conn.commit()
        except Exception:
            if write:
                conn.rollback()
            raise
        finally:
            conn.close()

    def overview(self):
        with self._cursor() as cursor:
            cursor.execute("""
                SELECT COUNT(*) AS total_cases,
                       COUNT(DISTINCT NULLIF(TRIM(`type`), '')) AS disease_count,
                       COUNT(DISTINCT NULLIF(TRIM(docHospital), '')) AS hospital_count,
                       COUNT(DISTINCT NULLIF(TRIM(department), '')) AS department_count
                FROM cases
            """)
            summary = cursor.fetchone()
            cursor.execute("""
                SELECT TRIM(`type`) AS name, COUNT(*) AS count
                FROM cases
                WHERE `type` IS NOT NULL AND TRIM(`type`) != ''
                GROUP BY TRIM(`type`)
                ORDER BY count DESC, name ASC
            """)
            diseases = cursor.fetchall()
        return {"summary": summary, "diseases": diseases}

    def graph_data(self, disease):
        with self._cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) AS count FROM cases WHERE TRIM(`type`) = %s",
                (disease,),
            )
            total = int(cursor.fetchone()["count"])
            if not total:
                return None
            groups = {}
            for kind, (field, _) in GRAPH_DIMENSIONS.items():
                # The interpolated identifier and limit are fixed module constants.
                cursor.execute(f"""
                    SELECT TRIM(`{field}`) AS name, COUNT(*) AS count
                    FROM cases
                    WHERE TRIM(`type`) = %s
                      AND `{field}` IS NOT NULL
                      AND TRIM(`{field}`) != ''
                    GROUP BY TRIM(`{field}`)
                    ORDER BY count DESC, name ASC
                    LIMIT {GRAPH_LIMIT}
                    """, (disease,))
                groups[kind] = cursor.fetchall()
        return total, groups

    def graph_cases(self, disease, kind, name):
        where = "TRIM(`type`) = %s"
        params = [disease]
        if kind != "disease":
            field = GRAPH_DIMENSIONS[kind][0]
            where += f" AND TRIM(`{field}`) = %s"
            params.append(name)
        params = tuple(params)
        with self._cursor() as cursor:
            cursor.execute(
                f"SELECT COUNT(*) AS count FROM cases WHERE {where}", params
            )
            total = int(cursor.fetchone()["count"])
            cursor.execute(f"""
                SELECT id, TRIM(`type`) AS disease,
                       NULLIF(TRIM(docHospital), '') AS hospital,
                       NULLIF(TRIM(department), '') AS department
                FROM cases
                WHERE {where}
                ORDER BY id DESC
                LIMIT {CASE_LIMIT}
                """, params)
            records = cursor.fetchall()
        return dict(total=total, records=records, limit=CASE_LIMIT)

    def search_options(self):
        with self._cursor() as cursor:
            options = {}
            for key in ("hospital", "department"):
                field = SEARCH_FIELDS[key]
                cursor.execute(f"""
                    SELECT DISTINCT TRIM(`{field}`) AS name
                    FROM cases
                    WHERE `{field}` IS NOT NULL AND TRIM(`{field}`) != ''
                    ORDER BY name ASC
                    LIMIT 1000
                    """)
                options[key] = [row["name"] for row in cursor.fetchall()]
        return options

    def search(self, keyword, filters, order, page, page_size):
        where, params = build_search_where(keyword, filters)
        order_sql = SEARCH_ORDERS[order]
        with self._cursor() as cursor:
            cursor.execute("SELECT COUNT(*) AS count FROM cases" + where, tuple(params))
            total = int(cursor.fetchone()["count"])
            last_page = max(1, (total + page_size - 1) // page_size)
            page = min(page, last_page)
            offset = (page - 1) * page_size
            cursor.execute(f"""
                SELECT id, NULLIF(TRIM(`type`), '') AS disease,
                       NULLIF(TRIM(docHospital), '') AS hospital,
                       NULLIF(TRIM(department), '') AS department
                FROM cases
                {where}
                ORDER BY id {order_sql}
                LIMIT %s OFFSET %s
                """, tuple(params) + (page_size, offset))
            records = cursor.fetchall()
        return dict(total=total, page=page, page_size=page_size, records=records)

    def comparison_data(self, disease_a, disease_b):
        with self._cursor() as cursor:
            counts = []
            for disease in (disease_a, disease_b):
                cursor.execute(
                    "SELECT COUNT(*) AS count FROM cases WHERE TRIM(`type`) = %s",
                    (disease,),
                )
                counts.append(int(cursor.fetchone()["count"]))
            if not all(counts):
                return None
            dimensions = {}
            for key, field in COMPARE_DIMENSIONS.items():
                groups = []
                for disease in (disease_a, disease_b):
                    cursor.execute(f"""
                        SELECT NULLIF(TRIM(`{field}`), '') AS name,
                               COUNT(*) AS count
                        FROM cases
                        WHERE TRIM(`type`) = %s
                        GROUP BY NULLIF(TRIM(`{field}`), '')
                        """, (disease,))
                    groups.append(cursor.fetchall())
                dimensions[key] = groups
        return counts, dimensions

    def list_history(self, page):
        with self._cursor() as cursor:
            cursor.execute("SELECT COUNT(*) AS count FROM case_explore_history")
            total = int(cursor.fetchone()["count"])
            page = min(page, max(1, (total + HISTORY_PAGE_SIZE - 1) // HISTORY_PAGE_SIZE))
            cursor.execute("""
                SELECT id, title, kind, params_json, created_at
                FROM case_explore_history
                ORDER BY id DESC LIMIT %s OFFSET %s
                """, (HISTORY_PAGE_SIZE, (page - 1) * HISTORY_PAGE_SIZE))
            items = cursor.fetchall()
        return dict(records=items, total=total, page=page, page_size=HISTORY_PAGE_SIZE)

    def save_history(self, title, kind, params):
        with self._cursor(write=True) as cursor:
            cursor.execute("""
                INSERT INTO case_explore_history (title, kind, params_json)
                VALUES (%s, %s, %s)
                """, (title, kind, json.dumps(params, ensure_ascii=False)))
            item_id = cursor.lastrowid
        return item_id

    def delete_history(self, item_id):
        with self._cursor(write=True) as cursor:
            cursor.execute("DELETE FROM case_explore_history WHERE id = %s", (item_id,))
            deleted = cursor.rowcount
        return deleted

    def export_records(self, params):
        where, values = build_search_where(params["keyword"], params)
        order = SEARCH_ORDERS[params["order"]]
        with self._cursor() as cursor:
            # One extra record detects a limit violation without silent truncation.
            cursor.execute(f"""
                SELECT id, NULLIF(TRIM(`type`), '') AS disease,
                       NULLIF(TRIM(docHospital), '') AS hospital,
                       NULLIF(TRIM(department), '') AS department
                FROM cases
                {where}
                ORDER BY id {order}
                LIMIT %s
                """, tuple(values) + (EXPORT_LIMIT + 1,))
            records = cursor.fetchall()
        return records
