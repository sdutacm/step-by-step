# Step-by-Step

面向多组织的做题进度追踪与远程评测平台（FastAPI + Vue 3 + Naive UI + PostgreSQL）。

详细设计与接口文档请查阅 [docs/README.md](./docs/README.md)。

## 快速启动（本地开发）

### 1. 启动 PostgreSQL
```bash
docker compose up -d postgres
```
（首次需先按 [.env.example](./.env.example) 创建 `.env` 并设置 `POSTGRES_PASSWORD`——compose 对它是必填的；本地沿用示例里的 `sbs`，与开发用 `DATABASE_URL` 一致。）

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

## 部署（Docker Compose）

整套服务由 [docker-compose.yml](./docker-compose.yml) 编排，镜像由根目录 [Dockerfile](./Dockerfile) 构建（两个目标：`app` = uv + Python 3.12 后端，`web` = nginx 托管前端构建产物并反代 `/api/`）。

| 服务 | 作用 | 说明 |
| --- | --- | --- |
| `postgres` | PostgreSQL 16 | 数据在命名卷 `pgdata`；仅绑定 `127.0.0.1:5432` |
| `migrate` | 一次性任务 | `alembic upgrade head && python -m app.scripts.seed_steps`，幂等，`app`/`worker` 启动前自动运行 |
| `app` | FastAPI | 单进程 uvicorn，仅供 `web` 内网访问 |
| `worker` | SDUTOJ 爬虫 | 同一镜像，`python -m app.worker` |
| `web` | nginx | [deploy/nginx.conf](./deploy/nginx.conf)：SPA 静态文件 + `/api/` 反代（含 SSE 专用 location） |

### 1. 配置 `.env`

在 `.env` 中设置（参考 [.env.example](./.env.example)）：`POSTGRES_PASSWORD`（必填）、`JWT_SECRET`、`CREDENTIAL_ENCRYPTION_KEY`、`SUPERADMIN_USERNAMES`、`SDUT_CRAWLER_USERNAME/PASSWORD`、`HTTP_BIND`（默认 `0.0.0.0:80`；若宿主机 nginx 反代并终止 TLS，则设为 `127.0.0.1:<port>`）。走 HTTPS 时再设 `COOKIE_SECURE=true`。`DATABASE_URL` 保持 localhost 写法即可——compose 会为容器自动注入指向 `postgres` 的地址。

### 2. 构建并启动
```bash
docker compose up -d --build
docker compose ps                      # migrate 应为 exited(0)，其余 running/healthy
curl -s http://<host>:${HTTP_BIND}/api/v1/health
```
之后更新代码同样执行 `docker compose up -d --build`：新迁移会先在 `migrate` 中执行，成功后才会重启 `app`/`worker`。

### 3. 日常运维
```bash
docker compose logs -f app worker      # 日志走 stdout，由 Docker 轮转（json-file, 10m × 5）
docker compose exec postgres pg_dump -U sbs step_by_step > backup.sql
docker compose exec app python -m app.scripts.seed_steps   # 手动重跑内置题单同步
```

### 4. 架构约束

- **`app` 只能单实例**：SSE 订阅与判题轮询协程保存在进程内存中，`--workers`、`--scale app=2` 或多副本负载均衡都会导致实时判题状态无法送达。`worker` 可多实例（数据库租约互斥），但当前只有一个任务，无需扩展。
- **前端必须与后端同源**：`frontend/src/api/client.ts` 固定请求 `/api/v1`，请始终通过 `web` 访问，不要单独暴露 `app`。
- **HTTPS**：在 `web` 前放置 Caddy / nginx / 云负载均衡终止 TLS 并转发到 `HTTP_BIND` 端口，同时设置 `COOKIE_SECURE=true`。

### 5. Google Analytics (GA4)

前端在 `frontend/src/utils/analytics.ts` 接入 GA4（衡量 ID `G-G5C80D1R0N`），仅生产构建加载，`pnpm dev` 不上报。路由跳转通过 `router.afterEach` 手动发送 `page_view`（`config` 已设 `send_page_view: false`），因此 GA 后台「数据流 → 增强型衡量功能 → 网页浏览量右侧齿轮」里需关闭「根据浏览器历史记录事件判断的页面更改」，避免重复计数。
