"""Application service / facade for all exploration use cases."""
from .domain import (
    COMPARE_TOP_LIMIT, EXPORT_LIMIT, build_comparison_dimension,
    build_relation_graph, history_item, normalize_history_params, serialize_search_csv,
)


class ExportLimitError(ValueError):
    """The requested export would exceed the configured record limit."""


class CaseExplorationService:
    def __init__(self, repository):
        self.repository = repository

    def overview(self):
        return self.repository.overview()

    def graph(self, disease):
        result = self.repository.graph_data(disease)
        if result is None:
            return None
        total, groups = result
        return build_relation_graph(disease, total, groups)

    def graph_cases(self, disease, kind, name):
        return self.repository.graph_cases(disease, kind, name)

    def search_options(self):
        return self.repository.search_options()

    def search(self, keyword, filters, order, page, page_size):
        return self.repository.search(keyword, filters, order, page, page_size)

    def compare(self, disease_a, disease_b):
        result = self.repository.comparison_data(disease_a, disease_b)
        if result is None:
            return None
        counts, dimensions = result
        return {
            "a": {"name": disease_a, "total": counts[0]},
            "b": {"name": disease_b, "total": counts[1]},
            "dimensions": {
                key: build_comparison_dimension(*groups)
                for key, groups in dimensions.items()
            },
            "top_limit": COMPARE_TOP_LIMIT,
        }

    def list_history(self, page):
        result = self.repository.list_history(page)
        return dict(result, records=[history_item(row) for row in result["records"]])

    def save_history(self, title, kind, params):
        # Validate again at the service boundary, independent of the HTTP controller.
        return self.repository.save_history(title.strip(), kind, normalize_history_params(kind, params))

    def delete_history(self, item_id):
        return self.repository.delete_history(item_id)

    def export_search(self, params):
        params = normalize_history_params("search", params)
        records = self.repository.export_records(params)
        if len(records) > EXPORT_LIMIT:
            raise ExportLimitError("导出最多支持5000条病例，请缩小筛选范围")
        return serialize_search_csv(records)
