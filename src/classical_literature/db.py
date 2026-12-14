"""PostgreSQL 数据访问；SQLAlchemy 连接池和显式空库初始化。"""
from __future__ import annotations

import os
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = "postgresql+psycopg://classical:classical_local_only@127.0.0.1:5433/classical_literature"
SCHEMA_FILE = PROJECT_ROOT / "db" / "schema.sql"


def database_path(value=None) -> str:
    """保留导入调用边界；返回数据库 URL，禁止误用旧 SQLite 文件。"""
    url = str(value or os.environ.get("DATABASE_URL", DEFAULT_DB))
    if make_url(url).drivername != "postgresql+psycopg":
        raise ValueError("本项目使用 PostgreSQL，请提供 postgresql+psycopg DATABASE_URL")
    return url


@lru_cache(maxsize=8)
def engine_for(url):
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)


class Record:
    """统一命名字段和位置读取，供既有逐字内容验证复用。"""
    def __init__(self, row):
        self.row = row

    def __getitem__(self, key):
        return self.row._mapping[key] if isinstance(key, str) else self.row[key]

    def __iter__(self):
        return iter(self.row)

    def keys(self):
        return self.row._mapping.keys()


class Result:
    def __init__(self, result):
        self.result = result

    def fetchone(self):
        row = self.result.fetchone()
        return Record(row) if row is not None else None

    def fetchall(self):
        return [Record(row) for row in self.result.fetchall()]

    def __iter__(self):
        return (Record(row) for row in self.result)


class Connection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, statement, values=()):
        # SQL 仅来自应用内部；把已有位置占位符绑定为 SQLAlchemy 参数。
        # 不对用户内容拼接 SQL，不将值插入 SQL 字符串。
        pieces = statement.split("?")
        if len(pieces) != len(values) + 1:
            raise ValueError("SQL 参数数量不匹配")
        bound = pieces[0]
        for i, piece in enumerate(pieces[1:]):
            bound += f":arg_{i}" + piece
        params = {f"arg_{i}": value for i, value in enumerate(values)}
        return Result(self.connection.execute(text(bound), params))

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def begin_import(self):
        # 同源并发导入串行化；事务结束自动释放，常规网页读取不受影响。
        self.execute("SELECT pg_advisory_xact_lock(83427001)")

    def check_constraints(self):
        # 让延迟外键在内容核验时实际检查，而非伪造 SQLite PRAGMA 结果。
        self.execute("SET CONSTRAINTS ALL IMMEDIATE")
        self.execute("SET CONSTRAINTS ALL DEFERRED")


@contextmanager
def connect(path=None, *, readonly=False):
    with engine_for(database_path(path)).connect() as connection:
        if readonly:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
        yield Connection(connection)


def initialize(path=None):
    with engine_for(database_path(path)).connect() as connection:
        connection.exec_driver_sql("SELECT pg_advisory_xact_lock(83427002)")
        existing = set(inspect(connection).get_table_names())
        if existing:
            raise ValueError("初始化仅允许空数据库；已有内容请直接执行明确的变更 SQL")
        connection.exec_driver_sql(SCHEMA_FILE.read_text())
        connection.commit()
        return {"initialized": True, "schema": "db/schema.sql"}


def check_schema(db):
    required = {"work", "work_version", "person", "source_record", "imported_package"}
    if not required <= set(inspect(db.connection).get_table_names()):
        raise ValueError("数据库缺少必要内容表；新环境请先运行 init-db")
