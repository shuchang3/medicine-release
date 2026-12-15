"""HTTP controller for the independent medical case exploration module."""
from flask import Blueprint, jsonify, current_app, request, Response
from pymysql.cursors import DictCursor
from utils.db_config import get_db_connection

# Re-export existing helpers and constants for compatibility with Phases 1–5.
from case_exploration.domain import (
    GRAPH_DIMENSIONS, GRAPH_LIMIT, CASE_LIMIT, SEARCH_FIELDS, SEARCH_ORDERS,
    SEARCH_PAGE_SIZES, COMPARE_DIMENSIONS, COMPARE_TOP_LIMIT, HISTORY_PAGE_SIZE,
    EXPORT_LIMIT, HISTORY_KINDS, build_search_where, build_comparison_dimension,
    normalize_history_params, history_item, safe_csv_cell,
)
from case_exploration.repository import CaseExplorationRepository
from case_exploration.service import CaseExplorationService, ExportLimitError

case_explore_bp = Blueprint("case_explore", __name__, url_prefix="/case-explore")


def service():
    # Inject the existing database connector; no global connection or new configuration.
    return CaseExplorationService(CaseExplorationRepository(get_db_connection, DictCursor))


def success(data):
    return jsonify(code=200, msg="success", data=data)


def graph_error(message, status):
    return jsonify(code=status, msg=message, data=None), status


@case_explore_bp.route("/overview", methods=["GET"])
def overview():
    try:
        return success(service().overview())
    except Exception:
        current_app.logger.exception("病例探索数据查询失败")
        return graph_error("病例数据查询失败，请检查数据库连接", 500)


@case_explore_bp.route("/graph", methods=["GET"])
def graph():
    disease = request.args.get("disease", "").strip()
    if not disease or len(disease) > 255:
        return graph_error("请选择有效的疾病类别", 400)
    try:
        result = service().graph(disease)
        if result is None:
            return graph_error("未找到该疾病的病例记录", 404)
        return success(result)
    except Exception:
        current_app.logger.exception("病例关联图谱查询失败")
        return graph_error("关联图谱查询失败，请检查数据库连接", 500)


@case_explore_bp.route("/graph/cases", methods=["GET"])
def graph_cases():
    disease = request.args.get("disease", "").strip()
    kind = request.args.get("kind", "disease").strip()
    name = request.args.get("name", "").strip()
    if not disease or len(disease) > 255:
        return graph_error("请选择有效的疾病类别", 400)
    if kind != "disease" and kind not in GRAPH_DIMENSIONS:
        return graph_error("不支持的节点类型", 400)
    if kind != "disease" and (not name or len(name) > 255):
        return graph_error("请选择有效的关联节点", 400)
    try:
        return success(service().graph_cases(disease, kind, name))
    except Exception:
        current_app.logger.exception("关联病例查询失败")
        return graph_error("关联病例查询失败，请检查数据库连接", 500)


@case_explore_bp.route("/search/options", methods=["GET"])
def search_options():
    try:
        return success(service().search_options())
    except Exception:
        current_app.logger.exception("病例检索选项查询失败")
        return graph_error("检索选项加载失败", 500)


@case_explore_bp.route("/search", methods=["GET"])
def search_cases():
    keyword = request.args.get("keyword", "").strip()
    filters = {key: request.args.get(key, "").strip() for key in SEARCH_FIELDS}
    order = request.args.get("order", "newest")
    try:
        page = int(request.args.get("page", "1"))
        page_size = int(request.args.get("page_size", "10"))
    except (TypeError, ValueError):
        return graph_error("分页参数必须是整数", 400)
    if page < 1 or page > 100000 or page_size not in SEARCH_PAGE_SIZES:
        return graph_error("无效的分页参数", 400)
    if order not in SEARCH_ORDERS:
        return graph_error("无效的排序方式", 400)
    if len(keyword) > 100 or any(len(value) > 255 for value in filters.values()):
        return graph_error("检索条件过长", 400)
    try:
        return success(service().search(keyword, filters, order, page, page_size))
    except Exception:
        current_app.logger.exception("病例高级检索失败")
        return graph_error("病例检索失败，请检查数据库连接", 500)


@case_explore_bp.route("/compare", methods=["GET"])
def compare_diseases():
    disease_a = request.args.get("a", "").strip()
    disease_b = request.args.get("b", "").strip()
    if not disease_a or not disease_b or max(len(disease_a), len(disease_b)) > 255:
        return graph_error("请选择两个有效的疾病类别", 400)
    if disease_a.casefold() == disease_b.casefold():
        return graph_error("请选择两种不同的疾病", 400)
    try:
        result = service().compare(disease_a, disease_b)
        if result is None:
            return graph_error("至少一个疾病类别没有匹配病例，请刷新疾病列表", 404)
        return success(result)
    except Exception:
        current_app.logger.exception("多维疾病对比查询失败")
        return graph_error("疾病对比查询失败，请检查数据库连接", 500)


@case_explore_bp.route("/history", methods=["GET"])
def list_history():
    try:
        page = int(request.args.get("page", "1"))
        if page < 1 or page > 100000:
            raise ValueError()
    except (ValueError, TypeError):
        return graph_error("无效的分页参数", 400)
    try:
        return success(service().list_history(page))
    except Exception:
        current_app.logger.exception("探索历史读取失败")
        return graph_error("历史读取失败，请确认已初始化探索历史表", 500)


@case_explore_bp.route("/history", methods=["POST"])
def save_history():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return graph_error("请提交有效的 JSON 对象", 400)
    kind = body.get("kind")
    title = body.get("title")
    if not isinstance(kind, str) or kind not in HISTORY_KINDS:
        return graph_error("无效的探索类型", 400)
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 120:
        return graph_error("方案名称必须为1至120个字符", 400)
    try:
        params = normalize_history_params(kind, body.get("params"))
    except ValueError as error:
        return graph_error(str(error), 400)
    try:
        item_id = service().save_history(title, kind, params)
        return success({"id": item_id})
    except Exception:
        current_app.logger.exception("探索方案保存失败")
        return graph_error("保存失败，请确认已初始化探索历史表", 500)


@case_explore_bp.route("/history/<int:item_id>", methods=["DELETE"])
def delete_history(item_id):
    if item_id < 1:
        return graph_error("无效的记录编号", 400)
    try:
        deleted = service().delete_history(item_id)
        if not deleted:
            return graph_error("该探索记录不存在", 404)
        return success({"id": item_id})
    except Exception:
        current_app.logger.exception("探索历史删除失败")
        return graph_error("删除探索记录失败", 500)


@case_explore_bp.route("/search/export", methods=["GET"])
def export_search():
    try:
        params = normalize_history_params("search", request.args.to_dict())
    except ValueError as error:
        return graph_error(str(error), 400)
    try:
        content = service().export_search(params)
        return Response(
            content, mimetype="text/csv",
            headers={"Content-Disposition": 'attachment; filename="case-search.csv"',
                     "Cache-Control": "no-store"},
        )
    except ExportLimitError as error:
        return graph_error(str(error), 400)
    except Exception:
        current_app.logger.exception("病例导出失败")
        return graph_error("病例导出失败", 500)
