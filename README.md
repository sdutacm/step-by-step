# Step-by-Step

面向算法训练与课程教学的多组织做题进度追踪与远程评测平台（FastAPI + Vue 3 + Naive UI + PostgreSQL）。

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

## 测试与构建

```bash
# 后端单元测试与 Lint
uv run pytest
uv run ruff check src tests alembic

# 前端类型检查与生产构建
cd frontend && pnpm build
```
