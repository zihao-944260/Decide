# Decide FastAPI Backend

本目录是 Decide 微信小程序当前云函数契约的独立 Python/FastAPI 复刻，覆盖 13 个业务 action 与 2 个定时任务。当前阶段只提供服务端，不修改或接入小程序代码。

## 1. 技术栈与运行要求

- Python 3.11+（本机验证版本：3.14.6）
- FastAPI / Uvicorn
- SQLAlchemy 2.x
- Pydantic v2 / pydantic-settings
- MySQL 5.7+（推荐 8.0）或 SQLite
- APScheduler

## 2. 快速开始（SQLite）

在 `backend/` 目录执行：

```bash
python -m venv .venv
# Git Bash
source .venv/Scripts/activate
# 或 Windows PowerShell: .venv\Scripts\Activate.ps1

python -m pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

默认数据库为 `backend/decide.db`，启动时通过 SQLAlchemy 自动建表。服务地址：

- 健康检查：`GET http://127.0.0.1:8000/health`
- OpenAPI 文档：`http://127.0.0.1:8000/docs`

本地请求必须携带可信身份头，例如：

```bash
curl -X POST http://127.0.0.1:8000/api/user/login \
  -H 'Content-Type: application/json' \
  -H 'X-Trusted-OpenId: local-user' \
  -d '{"nickName":"本地用户","avatarUrl":""}'
```

> `X-Trusted-OpenId` 只可用于本机或会剥离客户端身份头的受信任网关。禁止把该模式直接暴露到公网。

## 3. HTTP 契约

所有业务接口统一为：

```text
POST /api/{domain}/{action}
Content-Type: application/json
```

请求体直接就是原云函数的 `payload`，外层不再包 `action` 或 `payload`。成功与业务失败均返回 HTTP 200 和统一信封：

```json
{
  "code": 0,
  "message": "ok",
  "data": {},
  "serverTime": 1796044146150
}
```

错误码：

| code | 含义 |
| ---: | --- |
| 0 | 成功 |
| 1001 | 参数或内容不合法 |
| 1002 | 未登录 / 可信 openId 缺失 |
| 2001 | 无权限 |
| 3001 | 资源不存在 |
| 3002 | 计划已截止或不可操作 |
| 3003 | 重复操作 |
| 4001 | 写接口限流 |
| 5000 | 服务端异常 |

通用 5000 返回 `message="服务开小差了，请稍后重试"`、`data=null`，不向客户端泄漏异常详情。

### Action 映射

| HTTP 路由 | 原 CloudContract | 服务实现 |
| --- | --- | --- |
| `POST /api/user/login` | `user.login` | `app/services/user_service.py::login` |
| `POST /api/user/updateProfile` | `user.updateProfile` | `app/services/user_service.py::update_profile` |
| `POST /api/user/stats` | `user.stats` | `app/services/user_service.py::stats` |
| `POST /api/plan/create` | `plan.create` | `app/services/plan_service.py::create` |
| `POST /api/plan/update` | `plan.update` | `app/services/plan_service.py::update` |
| `POST /api/plan/remove` | `plan.remove` | `app/services/plan_service.py::remove` |
| `POST /api/plan/detail` | `plan.detail` | `app/services/plan_service.py::detail` |
| `POST /api/plan/list` | `plan.list` | `app/services/plan_service.py::list_public` |
| `POST /api/plan/myList` | `plan.myList` | `app/services/plan_service.py::my_list` |
| `POST /api/vote/submit` | `vote.submit` | `app/services/vote_service.py::submit` |
| `POST /api/comment/create` | `comment.create` | `app/services/comment_service.py::create` |
| `POST /api/comment/list` | `comment.list` | `app/services/comment_service.py::list_comments` |
| `POST /api/comment/remove` | `comment.remove` | `app/services/comment_service.py::remove` |

字段定义以 `src/types/cloud.ts`、`src/types/models.ts` 和 `cloudfunctions/common/src/` 为权威来源。

## 4. 已复刻的关键规则

### 身份与权限

- openId 只从 `OpenIdProvider` 取得，绝不读取 payload 中的 `openId`。
- 默认 `HeaderOpenIdProvider` 从配置的可信请求头读取 openId。
- 计划 update/remove 仅作者可操作。
- 评论可由评论作者或计划作者删除。
- 保留源码中的宽松点：投票不额外检查用户封禁状态；评论允许用户文档缺失并使用 fallback 作者信息。

### 校验与 JavaScript 语义

- 标题、昵称、评论等按 Unicode code point 计长，emoji 不会被拆成两个 UTF-16 单元。
- `asNumber` 接受数字、数字字符串、单元素数组和 JS `Number()` 可转换的布尔值，并拒绝非有限值。
- `asBoolean` 接受 `true/false/1/0/'1'/'0'`。
- 标题最多 40 字，评论最多 500 字，选项 2–10 个，计划配图 0–3 张，内容块 1–100 个。
- 保留现状边界：选项图片没有额外长度上限，`order` 不限制取值范围。

### 契约变更记录（与云函数源的有意偏离）

以下改动是对本 FastAPI 复刻的**有意收紧**，与云函数源 `cloudfunctions/` 的宽容口径不同，属已知契约变更（用户已拍板）：

- **`deadline` 收紧为整数并统一列类型（DOUBLE→BIGINT）**：`plan.create` / `plan.update` 的 `deadline` 现在只接受整数（epoch-ms，`0`=不限），非整数（如 `…890.5`）一律 `1001 INVALID_PARAM`。列由 `plans.deadline DOUBLE` 改为 `BIGINT`（与 `created_at`/`updated_at` 一致），Pydantic/模型注解同步为 `int`。云函数源 `asNumber` 宽容允许小数，本处仅对 deadline 一个字段收紧（`w/h`、选项 `order` 等其它数字字段保持原宽容语义）。惰性截止比较（`deadline<=now` / `>now`）与 `deadline=0` 默认值不受影响。
- **`/internal/scheduler/*` fail-closed**：未配置 `DECIDE_SCHEDULER_TOKEN` 时手动端点一律 401（不再无鉴权放行），见上文 §5。

### 投票

- `optionId` 非空时按选项投票，忽略 `type`，vote 记录中的 `type=0`。
- 否则 `type` 必须为 1（同意）或 2（不同意）。
- 作者不能给自己的计划投票。
- vote 使用确定性 ID `plan_id#open_id`，并由 `(plan_id, open_id)` 唯一约束保证一计划一用户一票。
- 插入 vote 与计数更新在同一事务内；简单票使用原子自增，选项票使用 `option_votes` 原子自增。
- 重复投票或改票返回 3003，并带权威 `votes/myVote/options/myOption`。
- 事务冲突最多重试 2 次；参与记录 `participations` 为 best-effort 写入。

### 评论 seq 与软删除

- 每个计划使用 `counters` 中的 `comment:<planId>` 原子自增 seq。
- 冲突重试一次，仍失败时退回 `max(seq)+1`。
- 评论插入与计划评论数更新不在同一事务，保留源码对账模型。
- 删除为软删除，`status=1`；列表仍返回该评论，但 `content=""`。
- 重复删除返回 3003。

### 分页

- 游标格式：`Base64("v1:<sort>:<id>")`。
- 计划按 `createdAt desc, id desc`，评论按 `seq asc, id asc`，joined 按 `lastActionAt desc, id desc`。
- 查询多取一条判断 `hasMore`。
- 分页源码存在注释与实现不一致：`paging.ts` 注释称末页游标为空，但可执行代码 `tail === null ? '' : encodeCursor(...)` 只要当前页非空就会返回最后一个游标。本实现复刻实际行为：非空末页 `nextCursor` 非空，只有空页才返回 `""`；`hasMore` 始终是是否继续翻页的权威字段。

### 限流

- 仅写 action 限流。
- key 为 `action:openId`，固定窗口默认 10 秒最多 5 次，第 6 次返回 4001。
- 内存实现最多 4096 个 bucket，超出清空。
- 可切换 Redis 实现用于多实例部署。

## 5. 定时任务

`SchedulerManager` 注册两个 job：

| job | 默认触发时间 | 行为 |
| --- | --- | --- |
| `expirePlans` | 每分钟第 0 秒 | 每批 100，最多 5 轮，将已到期且 `status=1` 的计划置为 2 |
| `reconcileCounts` | 每天 04:00 | 每批 40，重算简单票与正常评论数，仅漂移写回，不重算 optionVotes |

默认时区 `Asia/Shanghai`，默认时间预算 2200ms。对账游标存放在 `counters.reconcile:cursor`。

手动触发：

```bash
curl -X POST http://127.0.0.1:8000/internal/scheduler/expirePlans \
  -H 'X-Scheduler-Token: your-token'

curl -X POST http://127.0.0.1:8000/internal/scheduler/reconcileCounts \
  -H 'X-Scheduler-Token: your-token'
```

也支持短名 `expire`、`reconcile`。鉴权为 **fail-closed**：未配置 `DECIDE_SCHEDULER_TOKEN` 时该内部接口一律拒绝（HTTP 401，body `error=scheduler auth not configured`），不再放行；配置令牌后需携带匹配的 `X-Scheduler-Token` 头才放行。自动 APScheduler 在进程内独立触发、不经过此 HTTP 入口，不受影响。

## 6. 配置

配置可通过环境变量或 `backend/.env` 提供，统一前缀 `DECIDE_`。

| 配置 | 默认值 | 说明 |
| --- | --- | --- |
| `DECIDE_DATABASE_URL` | `sqlite:///./decide.db` | SQLAlchemy URL |
| `DECIDE_DB_AUTO_CREATE` | `true` | 启动时 `create_all`；生产 MySQL 建议建表后设为 false |
| `DECIDE_DB_ECHO` | `false` | SQL 日志 |
| `DECIDE_AUTH_MODE` | `header` | `header` / `dev_header` 使用可信头；其他值返回无身份 |
| `DECIDE_AUTH_HEADER_NAME` | `X-Trusted-OpenId` | 可信身份头名称 |
| `DECIDE_RATE_LIMIT_BACKEND` | `memory` | `memory` 或 `redis` |
| `DECIDE_RATE_LIMIT_COUNT` | `5` | 窗口内允许次数 |
| `DECIDE_RATE_LIMIT_WINDOW_MS` | `10000` | 固定窗口毫秒数 |
| `DECIDE_RATE_LIMIT_MAX_BUCKETS` | `4096` | 内存 bucket 上限 |
| `DECIDE_REDIS_URL` | `redis://127.0.0.1:6379/0` | Redis 限流地址 |
| `DECIDE_CONTENT_SAFETY_MODE` | `noop` | 当前为可插拔放行钩子 |
| `DECIDE_SCHEDULER_ENABLED` | `true` | 是否启动 APScheduler |
| `DECIDE_SCHEDULER_TIMEZONE` | `Asia/Shanghai` | IANA 时区 |
| `DECIDE_SCHEDULER_TOKEN` | 空 | 内部调度接口令牌 |
| `DECIDE_EXPIRE_BATCH_SIZE` | `100` | 到期任务批量 |
| `DECIDE_EXPIRE_MAX_ROUNDS` | `5` | 到期任务最大轮数 |
| `DECIDE_RECONCILE_BATCH_SIZE` | `40` | 对账批量 |
| `DECIDE_SCHEDULER_TIME_BUDGET_MS` | `2200` | 单次任务时间预算 |

## 7. MySQL

推荐 MySQL 8.0、utf8mb4。先创建数据库，再执行：

```bash
mysql -u USER -p DATABASE < schema.sql
```

然后配置：

```dotenv
DECIDE_DATABASE_URL=mysql+pymysql://decide:password@127.0.0.1:3306/decide?charset=utf8mb4
DECIDE_DB_AUTO_CREATE=false
```

`schema.sql` 包含 7 张表：`users`、`plans`、`votes`、`comments`、`participations`、`counters`、`option_votes`，并包含投票与参与关系的唯一约束。

## 7.1 真实 MySQL 验证脚手架（env-gated，供用户环境一键跑通）

真实 MySQL 需用户起实例；这里把它变成「一条命令」。本机**无需 `mysql` 客户端**——建表走 venv 里的 PyMySQL（`tests/mysql_bootstrap.py` 读取 `DECIDE_DATABASE_URL` 并逐条执行 `schema.sql`，验证 DDL 真能建表）。

**Docker 一键起 `mysql:8.0`（utf8mb4、建库、跑脚本、清理）：**

```bash
# 起（utf8mb4 + 建库 decide）
docker run -d --name decide-mysql -p 3306:3306 \
  -e MYSQL_ROOT_PASSWORD=decide -e MYSQL_DATABASE=decide -e MYSQL_CHARSET=utf8mb4 \
  mysql:8.0
# 等就绪（首次初始化约需数秒到数十秒）
docker exec decide-mysql mysqladmin ping -uroot -pdecide || true

# 一键验证：建表 + 全量契约/调度/并发用例（Git Bash）
cd backend
DECIDE_DATABASE_URL='mysql+pymysql://root:decide@127.0.0.1:3306/decide' ./run_mysql_tests.sh

# 跑完清理
docker rm -f decide-mysql
```

> 契约用例假设**干净库**（有按全量计数/分页的断言）。重复跑建议每次用新库或删库重建，否则脏数据会让分页/计数断言失真。原生 PowerShell 可用：`$env:DECIDE_DATABASE_URL='mysql+pymysql://...'; .\.venv\Scripts\python.exe tests\mysql_bootstrap.py; .\.venv\Scripts\python.exe -m pytest -q`。

**env-gated 并发用例**（`tests/test_mysql_concurrency.py`）：多线程并发打 `vote.submit` / `comment.create` / `comment.remove`，验证 `with_for_update()` 行锁 + 幂等 PK（`plan#openId` 唯一）+ 评论 `seq` 唯一 + 多方言 `INSERT...ON DUPLICATE KEY UPDATE` 在**真 InnoDB 多连接**下成立。`DECIDE_DATABASE_URL` 非 mysql 时整模块 **skip**（默认 SQLite / 未配置 / CI 安全，不 fail）。

**现在能跑 vs 需用户起 MySQL 才能跑：**

| 项 | 现状 |
| --- | --- |
| 默认 SQLite 全量契约/调度 + 新增 deadline 用例 | ✅ 现在能跑（`pytest -q` 全绿，MySQL 并发用例自动 skip） |
| DDL 建表真能在 `mysql:8.0` 执行 | ⏳ 需用户起 MySQL 后跑 `run_mysql_tests.sh`（本机 Docker 守护未起、无 mysql 客户端，无法代跑） |
| InnoDB 并发不变量（行锁/唯一键/deadlock 重试） | ⏳ 需用户起 MySQL 后 `run_mysql_tests.sh` 或 `DECIDE_DATABASE_URL=... pytest tests/test_mysql_concurrency.py` |

## 7.2 真机端到端核对清单（先接传输+身份）

小程序目前**尚未接入 FastAPI**（身份走可信 `X-Trusted-OpenId`、传输需薄代理/HTTP，均未接），真机 E2E 要先接好传输+身份才能做。**真机验证由用户自做（DevTools 自动化本机不可用）**。接好后逐项核对：

- `plan.update`：已登录非作者（缺 users 文档）→ **1002 静默重登**；已登录非作者（有文档）→ **2001**（锁死 1002 先于 2001 的判定顺序）。
- `/internal/scheduler/*`：未配 `DECIDE_SCHEDULER_TOKEN` → **401**（fail-closed）；配了匹配令牌 → 正常。
- 重复投票：同 voter 再投 → **3003 静默重取 detail**（返回权威 `votes/myVote/options/myOption`）。
- 分页末页：非空末页 `nextCursor` 非空、空页 `""`；`hasMore` 为权威翻页字段。
- 限流：同一 openId 同一写 action 第 **6 次 → 4001**（10s 窗口 5 次）。

## 8. 可插拔模块

- `app/auth.py`：`OpenIdProvider` 协议与默认可信头实现。
- `app/ratelimit.py`：`RateLimiter` 协议、内存实现与 Redis 实现。
- `app/content_safety.py`：`ContentSafety` 协议与默认 noop 实现。
- `app/scheduler/manager.py`：调度器配置、job 注册与手动触发。

后续接入微信登录、内容审核或真实调度平台时，可在这些边界替换实现，无需改动业务 service。

## 9. 测试与验证

```bash
cd backend
python -m pytest -q
python -m compileall -q app tests
```

契约测试使用 SQLite 内存库，覆盖：

- 13 个 action 注册与统一信封；
- 1001/1002/2001/3001/3002/3003/4001/5000；
- 计划生命周期、权限、code-point 校验与选项规则；
- 简单投票幂等、选项投票计数、权威返回；
- 评论 seq、软删除、重复删除、缺失用户；
- 分页、非法游标、joined 与 stats；
- 限流、定时任务注册、手动触发、幂等、对账、游标复位与时间预算；
- MySQL DDL 的关键表和唯一约束静态检查；
- `deadline` 整数收紧（小数→1001、整数/0 正常，见 §4 契约变更记录）；
- 真实 InnoDB 并发用例（env-gated，`DECIDE_DATABASE_URL` 非 mysql 时 skip）：行锁、幂等 PK、评论 seq 唯一。

本机已完成真实 Uvicorn 网络 smoke：`/health`、1002、登录、创建计划、投票、评论和手动 `expirePlans` 均返回预期结果。MySQL DDL 现由 `tests/mysql_bootstrap.py` 在真实实例上执行校验（需用户起 MySQL），本地默认仍为静态校验。

## 10. 当前未覆盖

- 小程序接入、`wx.cloud` 代理、code2session、JWT（真机 E2E 核对清单见 §7.2）。
- 微信内容安全审核与云存储上传。
- 历史数据迁移。
- 真实 MySQL 8.0 的**执行**：脚手架（`run_mysql_tests.sh` + 并发用例）已就绪，但需用户在起好 MySQL 后跑（本机 Docker 守护未起、无 mysql 客户端，无法代跑）。
- 生产级多实例部署、Redis 高可用和监控告警。

本目录新增内容不修改 `src/`、`cloudfunctions/`、`dist/` 或仓库根 `package.json`。
