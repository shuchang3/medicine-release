from functools import wraps, lru_cache
from flask import Blueprint, jsonify, request, current_app
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, create_engine, func
from sqlalchemy.engine import URL
from sqlalchemy.orm import declarative_base, sessionmaker
from utils.db_config import get_db_config

drug_bp = Blueprint("drug", __name__, url_prefix="/api/drug")
Base = declarative_base()
CATEGORIES = ("内服", "外用", "注射")
MAX_INT = 2147483647


class Drug(Base):
    __tablename__ = "drug"
    id = Column(Integer, primary_key=True, autoincrement=True)
    drug_name = Column(String(100), nullable=False)
    spec = Column(String(100))
    stock_num = Column(Integer, nullable=False, default=0)
    warn_num = Column(Integer, nullable=False, default=10)
    producer = Column(String(100))
    category = Column(String(50))
    create_time = Column(DateTime, server_default=func.now())
    update_time = Column(DateTime, server_default=func.now(), onupdate=func.now())


class DrugInRecord(Base):
    __tablename__ = "drug_in_record"
    id = Column(Integer, primary_key=True, autoincrement=True)
    # 删除主表时仅解除外键；原药品编号永久保留。
    drug_id = Column(Integer, ForeignKey("drug.id", ondelete="SET NULL"), nullable=True)
    original_drug_id = Column(Integer, nullable=False, index=True)
    change_num = Column(Integer, nullable=False)
    remark = Column(String(200))
    create_time = Column(DateTime, server_default=func.now())


@lru_cache(maxsize=1)
def session_factory():
    cfg = get_db_config()
    url = URL.create("mysql+pymysql", username=cfg["user"], password=cfg["password"],
                     host=cfg["host"], port=cfg["port"], database=cfg["database"],
                     query={"charset": cfg["charset"]})
    return sessionmaker(bind=create_engine(url, pool_pre_ping=True, pool_recycle=1800))


def endpoint(fn):
    """每次请求独立事务，任何失败均回滚并关闭连接。"""
    @wraps(fn)
    def wrapped():
        try:
            with session_factory()() as db:
                with db.begin():
                    data = fn(db)
            return jsonify(code=200, msg="success", data=data)
        except ValueError as exc:
            return jsonify(code=400, msg=str(exc), data=None)
        except Exception:
            current_app.logger.exception("药品库存接口异常")
            return jsonify(code=400, msg="操作失败，请检查数据库配置或稍后重试", data=None)
    return wrapped


def integer(value, label, minimum=0, maximum=MAX_INT):
    if type(value) is str and value.isascii() and value.isdecimal() and len(value) <= 10:
        value = int(value)
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{label}必须为{minimum}至{maximum}之间的整数")
    return value


def payload():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("请求参数必须为JSON对象")
    return data


def fields(data):
    result = {}
    for key, label in (("drug_name", "药品名称"), ("spec", "规格"), ("producer", "生产厂家")):
        value = data.get(key, "")
        if not isinstance(value, str) or len(value.strip()) > 100:
            raise ValueError(label + "必须为不超过100字符的文本")
        result[key] = value.strip()
    if not result["drug_name"]:
        raise ValueError("药品名称不能为空")
    if data.get("category") not in CATEGORIES:
        raise ValueError("请选择有效药品分类")
    result.update(category=data["category"],
                  stock_num=integer(data.get("stock_num"), "当前库存"),
                  warn_num=integer(data.get("warn_num"), "预警阈值"))
    return result


def serialize(obj, keys):
    result = {}
    for key in keys.split():
        value = getattr(obj, key)
        result[key] = value.strftime("%Y-%m-%d %H:%M:%S") if hasattr(value, "strftime") else value
    return result


def locked_drug(db, drug_id):
    drug = db.query(Drug).filter(Drug.id == drug_id).with_for_update().one_or_none()
    if drug is None:
        raise ValueError("药品不存在或已删除")
    return drug


def record(db, drug, delta, remark):
    db.add(DrugInRecord(drug_id=drug.id, original_drug_id=drug.id,
                        change_num=delta, remark=remark))


@drug_bp.route("/list", methods=["GET"])
@endpoint
def list_drugs(db):
    page = integer(request.args.get("page", "1"), "页码", 1)
    size = integer(request.args.get("size", "10"), "每页数量", 1, 100)
    category = request.args.get("category", "")
    warn = integer(request.args.get("warn_filter", "0"), "预警筛选", 0, 1)
    query = db.query(Drug)
    if category:
        if category not in CATEGORIES:
            raise ValueError("药品分类无效")
        query = query.filter(Drug.category == category)
    if warn:
        query = query.filter(Drug.stock_num < Drug.warn_num)
    total = query.count()
    rows = query.order_by(Drug.id.desc()).offset((page - 1) * size).limit(size).all()
    return {"total": total, "list": [serialize(row, "id drug_name spec stock_num warn_num producer category create_time update_time") for row in rows]}


@drug_bp.route("/add", methods=["POST"])
@endpoint
def add_drug(db):
    drug = Drug(**fields(payload()))
    db.add(drug)
    db.flush()
    if drug.stock_num > 0:
        record(db, drug, drug.stock_num, "药品新建初始化")
    return {"id": drug.id}


@drug_bp.route("/update", methods=["PUT"])
@endpoint
def update_drug(db):
    data = payload()
    values = fields(data)
    drug = locked_drug(db, integer(data.get("id"), "药品ID", 1))
    delta = values["stock_num"] - drug.stock_num
    for key, value in values.items():
        setattr(drug, key, value)
    if delta:
        record(db, drug, delta, "盘点调整")
    return {"id": drug.id}


@drug_bp.route("/delete", methods=["DELETE"])
@endpoint
def delete_drug(db):
    data = request.args if "id" in request.args else payload()
    drug = locked_drug(db, integer(data.get("id"), "药品ID", 1))
    db.delete(drug)
    return None


@drug_bp.route("/record", methods=["GET"])
@endpoint
def list_records(db):
    drug_id = integer(request.args.get("drug_id"), "药品ID", 1)
    rows = db.query(DrugInRecord).filter(DrugInRecord.original_drug_id == drug_id).order_by(
        DrugInRecord.create_time.desc(), DrugInRecord.id.desc()).all()
    return [serialize(row, "id change_num remark create_time") for row in rows]
