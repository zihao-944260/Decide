#!/usr/bin/env bash
# 一键在真实 MySQL 上验证 Decide backend：建表（DDL）+ 全量契约/调度/并发用例。
# 本机无需 mysql 客户端——建表走 venv 里的 PyMySQL（tests/mysql_bootstrap.py）。
#
# 用法：
#   cd backend
#   DECIDE_DATABASE_URL='mysql+pymysql://user:pass@127.0.0.1:3306/decide' ./run_mysql_tests.sh
#
# 先用 Docker 起一个 utf8mb4 的 mysql:8.0 并建库（一键，跑完可 down 清理）：
#   docker run -d --name decide-mysql -p 3306:3306 -e MYSQL_ROOT_PASSWORD=decide \
#     -e MYSQL_DATABASE=decide -e MYSQL_CHARSET=utf8mb4 mysql:8.0
#   # 连接串：mysql+pymysql://root:decide@127.0.0.1:3306/decide
#   # 跑完清理：docker rm -f decide-mysql
#
# 说明：契约用例假设一个「干净」的库。若要重复跑，建议每次用一个新库（或先删库重建），
# 因为用例里有按全量计数/分页的断言（如 pageSize 上限）在脏库上会失真。

set -euo pipefail

BACKEND_ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$BACKEND_ROOT"

# 选 venv 解释器：Windows venv 在 .venv/Scripts，其它平台在 .venv/bin
if [ -x ".venv/Scripts/python.exe" ]; then PY=".venv/Scripts/python.exe"; else PY=".venv/bin/python"; fi

: "${DECIDE_DATABASE_URL:?请设置 DECIDE_DATABASE_URL=mysql+pymysql://user:pass@host:3306/db}"
case "$DECIDE_DATABASE_URL" in
  mysql*|mysql+pymysql*) ;;
  *) echo "DECIDE_DATABASE_URL 必须是 mysql(+pymysql) DSN，实际：$DECIDE_DATABASE_URL" >&2; exit 1 ;;
esac

# 1) 对目标库执行 schema.sql（验证 DDL 真能建表）
"$PY" tests/mysql_bootstrap.py

# 2) 全量用例跑在 MySQL 上：契约 + 调度 + env-gated 并发用例（此时会真正执行）
DECIDE_DATABASE_URL="$DECIDE_DATABASE_URL" \
DECIDE_DB_AUTO_CREATE="${DECIDE_DB_AUTO_CREATE:-false}" \
"$PY" -m pytest -q
