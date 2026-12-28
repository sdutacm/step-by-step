# Step-by-Step

面向多组织的做题进度追踪与远程评测平台（FastAPI + Vue 3 + Naive UI + PostgreSQL）。

详细设计与接口文档请查阅 [docs/README.md](./docs/README.md)。

## 快速启动（本地开发）

### 1. 启动 PostgreSQL
```bash
docker compose up -d postgres
```

### 2. 配置环境变量并初始化数据库
参考 [.env.example](./.env.example) 在 `.env` 中补充 `DATABASE_URL`、`JWT_SECRET`、`CREDENTIAL_ENCRYPTION_KEY`、`SUPERADMIN_USERNAMES`：
```bash
uv run alembic upgrade head
uv run python -m app.scripts.seed_steps
```

### 3. 启动后端（FastAPI）
```bash
uv run uvicorn app.main:app --reload --port 8000
```

### 4. 启动前端（Vue 3 + Vite + Naive UI）
```bash
cd frontend
pnpm install
pnpm dev
```
访问 `http://localhost:5173`，直接使用 SDUTOJ 账号密码登录即可。

## 日志

服务启动时（lifespan）自动配置 [loguru](https://github.com/loguru/loguru)：控制台彩色输出 + `logs/sbs.log`（每日轮转、保留 30 天、zip 压缩）。uvicorn / sqlalchemy / `remote` 包的 stdlib 日志统一桥接进同一格式。

```
2026-12-28 18:17:11.452 | INFO | 78f782ce315e | 1 | app.core.middleware:__call__:56 - GET /api/v1/health -> 200 in 3ms
                                      └ request_id  └ user_id（已登录时）
```

- 每个请求分配/透传 `X-Request-ID`，同一请求内的所有日志（含后台任务的 scrape 审计行）共用该 id，便于关联 `ScrapeLog` 表。
- 级别：`ERROR` 未捕获异常 / 启动失败；`WARNING` 远程会话过期、429、重试、同步部分失败；`INFO` 启停、每请求访问行、同步/提交结果；`DEBUG` 每次对 OJ 的 HTTP 请求与重试细节（`LOG_LEVEL=DEBUG` 开启）。
- 环境变量见 [.env.example](./.env.example) 的 `LOG_*`：`LOG_LEVEL`、`LOG_FILE_ENABLED`、`LOG_DIR`、`LOG_RETENTION_DAYS`、`LOG_DIAGNOSE`（会打印变量值，仅限开发）。
- 约定：绝不记录 cookie / 密码 / JWT / 提交代码；用 `log.info("{x}", x=x)` 占位符而非 f-string。`app` 内用 `from app.core.logging import log`，`remote` 包保持 stdlib `logging`（由桥接统一格式）。

## 测试与构建

```bash
# 后端单元测试与 Lint
uv run pytest
uv run ruff check src tests alembic

# 前端类型检查与生产构建
cd frontend && pnpm build
```
