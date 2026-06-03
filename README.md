# B2B 销售客户搜索工具 v3.0

> AI 驱动的企业级 B2B 客户发现与验证平台（工业级架构）

## 简介

多平台并发搜索中国企业信息，AI 智能提取联系方式，8 级交叉验证确保数据可信度。
v3.0 工业级升级：分布式任务队列、Redis 缓存、GraphQL API、WebSocket 实时推送、RBAC 权限管理、OpenTelemetry 追踪、Docker 容器化部署。

## 快速启动

### Docker 部署（推荐）

```bash
docker-compose up -d
```

### 本地开发

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env 填入你的 API Key

# 3. 安装 Playwright 浏览器
playwright install chromium

# 4. 启动应用
python -m uvicorn app.main:app --reload --port 8000

# 5. 访问界面
# 搜索页: http://localhost:8000/
# 线索管理: http://localhost:8000/leads
# 数据看板: http://localhost:8000/dashboard
# API 文档: http://localhost:8000/docs
# GraphQL: http://localhost:8000/graphql
```

## 架构

```
用户界面 (Jinja2 + HTML + WebSocket)
    ↓
API 路由层 (FastAPI Routers + GraphQL + REST v1/v2)
    ↓
业务服务层 (Search Service + Verification + RBAC)
    ↓
缓存层 (Redis / 内存回退)
    ↓
工具系统层 (Tools Registry + Executor)
    ↓
任务队列层 (Celery + Redis Broker)
    ↓
平台适配器层 (8 个数据源)
    ↓
外部数据源 (天眼查/企查查/爱企查/必应/1688/工商系统/114/AI提取)
    ↓
可观测层 (OpenTelemetry + Prometheus + 结构化日志)
```

## v3.0 新功能

| 模块 | 说明 |
|------|------|
| **Redis 缓存** | 分布式缓存，支持连接池、TTL、命名空间，自动回退内存 |
| **Celery 任务队列** | 分布式异步搜索、批量验证、定时报告，支持优先队列路由 |
| **WebSocket 实时推送** | 搜索进度推送、任务状态通知、实时数据更新 |
| **GraphQL API** | 基于 Strawberry 的 GraphQL 接口，灵活数据查询 |
| **RBAC 权限管理** | 4 级角色（Viewer/Sales/Manager/Admin），20+ 细粒度权限 |
| **OpenTelemetry** | 分布式追踪，自动追踪 HTTP/DB/HTTPX 调用 |
| **Alembic 迁移** | 数据库版本化迁移，支持 PostgreSQL/SQLite |
| **Docker 部署** | Dockerfile + docker-compose，一键部署（App + PostgreSQL + Redis + Celery） |
| **国际化 i18n** | 中英文双语支持，可扩展 |
| **PDF 导出** | 支持 reportlab/xhtml2pdf 导出 PDF 报告 |

## API 列表

| 方法 | 路径 | 功能 |
|------|------|------|
| POST | `/api/search/` | 多平台并发搜索 |
| GET | `/api/leads/` | 线索列表 |
| GET | `/api/export/csv` | 导出 CSV |
| GET | `/api/export/excel` | 导出 Excel |
| POST | `/api/verification/contact/{id}` | 8 级验证 |
| GET | `/api/dashboard/stats` | 看板统计 |
| GET | `/api/tools/list` | 可用工具列表 |
| POST | `/api/tools/execute` | 执行工具 |
| POST | `/api/agents/search` | 协作搜索 |
| POST | `/api/agents/search/async` | 异步协作搜索 |
| GET | `/api/tasks/{id}` | 查询任务状态 |
| POST | `/api/llm/chat` | LLM 对话 |
| GET | `/api/observability/stats` | 可观测性统计 |
| POST | `/api/agents/reflect` | 搜索质量反思 |
| POST | `/api/tools/company_graph` | 公司关系图谱 |
| WS | `/ws/search/{task_id}` | 搜索进度推送 |
| WS | `/ws/notifications` | 实时通知 |
| WS | `/ws/tasks` | 任务状态推送 |
| POST | `/graphql` | GraphQL 查询与变更 |
| GET | `/api/ws/stats` | WebSocket 连接统计 |

## 技术栈

| 组件 | 技术 |
|------|------|
| Web 框架 | FastAPI + Uvicorn |
| 数据库 | SQLite / PostgreSQL + SQLAlchemy + Alembic |
| 缓存 | Redis（自动回退内存） |
| 任务队列 | Celery + Redis Broker |
| 网页解析 | BeautifulSoup4 + lxml |
| 浏览器自动化 | Playwright |
| AI 提取 | ScrapeGraphAI + LLM |
| GraphQL | Strawberry |
| 实时推送 | WebSocket |
| 权限管理 | RBAC（4 级角色 20+ 权限） |
| 追踪 | OpenTelemetry + Prometheus |
| 定时任务 | APScheduler + Celery Beat |
| 日志 | Loguru（结构化） |
| 国际化 | Babel + 自定义 i18n |
| 容器化 | Docker + docker-compose |
| 测试 | pytest + pytest-asyncio + pytest-cov |

## 测试

```bash
pytest tests/ -v --tb=short
```

当前测试状态：**1000 passed, 12 skipped**（可选依赖跳过）

## 配置说明

| 环境变量 | 说明 | 默认值 |
|----------|------|--------|
| `DATABASE_URL` | 数据库连接 | `sqlite:///./lead_finder.db` |
| `REDIS_URL` | Redis 缓存 | `redis://localhost:6379/0` |
| `CELERY_BROKER_URL` | Celery 消息代理 | `redis://localhost:6379/1` |
| `TIANYANCHA_API_KEY` | 天眼查 API Key | 无 |
| `QICHACHA_API_KEY` | 企查查 API Key | 无 |
| `SCRAPEGRAPH_API_BASE` | LLM API 地址 | DeepSeek |
| `SCRAPEGRAPH_API_KEY` | LLM API Key | 无 |
| `WEBSOCKET_ENABLED` | 启用 WebSocket | `true` |
| `GRAPHQL_ENABLED` | 启用 GraphQL | `true` |
| `TELEMETRY_ENABLED` | 启用 OpenTelemetry | `false` |
| `DEFAULT_LOCALE` | 默认语言 | `zh` |
| `RBAC_ENABLED` | 启用 RBAC | `false` |
| `APP_HOST` | 监听地址 | `0.0.0.0` |
| `APP_PORT` | 监听端口 | `8000` |

## 许可证

MIT
