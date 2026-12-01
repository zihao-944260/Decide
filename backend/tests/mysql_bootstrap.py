"""对目标 MySQL 库执行 schema.sql（验证 DDL 真能建表），无需本机 mysql 客户端。

只读 `DECIDE_DATABASE_URL`（必须为 `mysql(+pymysql)` DSN 且带库名），用 venv 里的
PyMySQL 连接并把 schema.sql 逐条执行（`CREATE TABLE IF NOT EXISTS`，幂等可重跑）。

用法（由 run_mysql_tests.sh 调用，也可单独跑）：
    DECIDE_DATABASE_URL='mysql+pymysql://user:pass@host:3306/decide' \
        ./.venv/Scripts/python.exe tests/mysql_bootstrap.py
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pymysql

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schema.sql"
EXPECTED_TABLES = ("users", "plans", "votes", "comments", "participations", "counters", "option_votes")


def _dsn() -> str:
    dsn = os.environ.get("DECIDE_DATABASE_URL", "")
    if not dsn.lower().startswith("mysql"):
        raise SystemExit("mysql_bootstrap needs DECIDE_DATABASE_URL starting with mysql (or mysql+pymysql)")
    return dsn


def _pymysql_kwargs(dsn: str) -> dict:
    # 用 SQLAlchemy 的 URL 解析，避免手搓 split 处理 user:pass@host:port/db?query 各种边界
    from sqlalchemy.engine import make_url

    url = make_url(dsn)
    if not url.database:
        raise SystemExit(f"DECIDE_DATABASE_URL must include a database name, got: {dsn}")
    return {
        "host": url.host or "127.0.0.1",
        "port": int(url.port or 3306),
        "user": url.username or "root",
        "password": url.password or "",
        "database": url.database,
        "charset": "utf8mb4",
    }


def _split_statements(sql: str) -> list[str]:
    # schema.sql 只有 SET/CREATE TABLE 等纯 DDL，无过程体里的分号，按 `;` 切分安全
    out: list[str] = []
    for raw in sql.split(";"):
        statement = raw.strip()
        if statement and not statement.startswith("--"):
            out.append(statement)
    return out


def main() -> None:
    dsn = _dsn()
    conn = pymysql.connect(**_pymysql_kwargs(dsn))
    try:
        with conn.cursor() as cur:
            sql = SCHEMA_PATH.read_text(encoding="utf-8")
            for statement in _split_statements(sql):
                cur.execute(statement)
            conn.commit()
            placeholders = ",".join(["%s"] * len(EXPECTED_TABLES))
            cur.execute(
                "SELECT table_name FROM information_schema.tables "
                f"WHERE table_schema = DATABASE() AND table_name IN ({placeholders})",
                EXPECTED_TABLES,
            )
            present = {row[0] for row in cur.fetchall()}
        missing = [t for t in EXPECTED_TABLES if t not in present]
        if missing:
            raise SystemExit(f"schema.sql applied but tables missing after execution: {missing}")
        print(f"mysql_bootstrap ok: database={dsn.rsplit('/', 1)[-1]} tables={','.join(EXPECTED_TABLES)}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
