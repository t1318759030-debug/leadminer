"""
B2B 销售客户搜索工具（晶格叙事操作系统 - 企业版）
FastAPI 主入口

v2.0 升级亮点：
- 工具系统：多搜索引擎路由、浏览器自动化、技术栈检测、子域名发现
- LLM 适配器：支持 OpenAI/Anthropic/DeepSeek/通义千问/Groq
- 多智能体协作：发现者→验证者→评分者
- 异步任务队列：后台搜索不卡顿
- 向量记忆：积累行业认知
- APScheduler：定时任务自动化

v2.1 运维升级：
- Prometheus 指标端点 /metrics
- 优雅关闭（SIGTERM/SIGINT 信号处理）
- 请求ID中间件
- 增强健康检查
- 结构化日志
"""

import asyncio
import signal
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, select_autoescape
from loguru import logger
from pathlib import Path
from slowapi.errors import RateLimitExceeded
from slowapi import _rate_limit_exceeded_handler

from app.config import settings
from app.database import init_db, check_db_health
from app.exceptions import (
    LeadMinerError, PlatformError, ParseError, RateLimitError,
    AuthError, InputValidationError, NotFoundError, ConflictError,
)
from app.middleware import APIKeyMiddleware, AuditMiddleware, RequestSizeLimitMiddleware, SecurityHeadersMiddleware, RequestIDMiddleware
from app.security.csrf import CSRFMiddleware
from app.rate_limit import limiter
from app.routers import search as search_router
from app.routers import leads as leads_router
from app.routers import export as export_router
from app.routers import verification as verification_router
from app.routers import dashboard as dashboard_router
from app.routers import tools_api as tools_router
from app.routers import follow_ups as follow_ups_router
from app.routers import batch_search as batch_search_router
from app.routers import competitive as competitive_router
from app.routers import recommendation as recommendation_router
from app.routers import insight as insight_router
from app.routers import outreach as outreach_router
from app.routers import analytics as analytics_router
from app.routers import monitor as monitor_router
from app.routers import triggers as triggers_router
from app.routers import notifications as notifications_router
from app.routers import health as health_router

from app.i18n import set_locale

scheduler = None
_shutdown_event = asyncio.Event()
_is_shutting_down = False

SHUTDOWN_TIMEOUT = 30.0


def _signal_handler(signum: int, frame) -> None:
    """信号处理器：收到 SIGTERM/SIGINT 时触发优雅关闭"""
    global _is_shutting_down
    if _is_shutting_down:
        logger.warning("已在关闭中，忽略重复信号")
        return
    _is_shutting_down = True
    sig_name = signal.Signals(signum).name
    logger.info(f"收到信号 {sig_name}，开始优雅关闭...")
    _shutdown_event.set()


signal.signal(signal.SIGINT, _signal_handler)
signal.signal(signal.SIGTERM, _signal_handler)


def is_shutting_down() -> bool:
    """检查应用是否正在关闭"""
    return _is_shutting_down


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理（替代已弃用的 on_event）"""
    global scheduler

    logger.info("正在启动 B2B 销售客户搜索工具...")
    init_db()
    logger.info("数据库初始化完成")

    from app.observability import setup_structured_logging
    setup_structured_logging(json_format=False)

    import httpx
    from app.adapters.registry import registry
    shared_client = httpx.AsyncClient(
        timeout=30.0,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
        },
        follow_redirects=True,
    )
    registry.set_shared_client(shared_client)

    from app.adapters.tianyancha import TianyanchaAdapter
    from app.adapters.qichacha import QichachaAdapter
    from app.adapters.aiqicha import AiqichaAdapter
    from app.adapters.search_engine import SearchEngineAdapter
    from app.adapters.wangshang114 import Wangshang114Adapter
    from app.adapters.gsxt import GsxtAdapter
    from app.adapters.scrape_graph import ScrapeGraphAdapter
    from app.adapters.alibaba import AlibabaAdapter

    registry.register(SearchEngineAdapter())
    registry.register(AiqichaAdapter())
    registry.register(GsxtAdapter())
    registry.register(Wangshang114Adapter())
    registry.register(AlibabaAdapter())
    registry.register(ScrapeGraphAdapter())
    registry.register(TianyanchaAdapter(client=shared_client))
    registry.register(QichachaAdapter(client=shared_client))

    available = registry.get_available()
    logger.info(f"已注册 {registry.count} 个平台适配器，其中 {len(available)} 个可用")

    setup_scheduler()

    from app.tools.register import register_all_tools
    reg = register_all_tools()
    logger.info(f"工具系统已初始化，{reg.count} 个工具已注册")

    from app.routers.tools_api import on_startup
    await on_startup()

    set_locale(settings.DEFAULT_LOCALE)

    if getattr(settings, "TELEMETRY_ENABLED", False):
        try:
            from app.telemetry import setup_telemetry
            setup_telemetry(app)
            logger.info("OpenTelemetry 分布式追踪已启用")
        except Exception as e:
            logger.warning(f"OpenTelemetry 初始化失败（跳过）: {e}")

    if getattr(settings, "GRAPHQL_ENABLED", True):
        try:
            from app.graphql_schema import register_graphql
            register_graphql(app)
        except Exception as e:
            logger.warning(f"GraphQL 初始化失败（跳过）: {e}")

    if getattr(settings, "WEBSOCKET_ENABLED", True):
        try:
            from app.websocket import register_websocket_routes
            register_websocket_routes(app)
        except Exception as e:
            logger.warning(f"WebSocket 初始化失败（跳过）: {e}")

    from app.metrics import PROMETHEUS_AVAILABLE
    if PROMETHEUS_AVAILABLE:
        logger.info("Prometheus 指标已启用，端点: /metrics")
    else:
        logger.info("prometheus_client 未安装，指标端点不可用")

    yield

    logger.info("开始优雅关闭...")

    if scheduler and scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("APScheduler 已停止接收新任务")

    logger.info(f"等待进行中的请求完成，超时 {SHUTDOWN_TIMEOUT}s...")
    try:
        await asyncio.wait_for(_shutdown_event.wait(), timeout=0.1)
    except asyncio.TimeoutError:
        pass

    await asyncio.sleep(0.5)

    from app.adapters.registry import registry
    shared_client = registry.get_shared_client()
    if shared_client:
        await shared_client.aclose()
        logger.info("HTTP 连接池已关闭")

    from app.llm.providers import close_llm_client
    await close_llm_client()
    logger.info("LLM 客户端已关闭")

    if scheduler and scheduler.running:
        scheduler.shutdown(wait=True)
        logger.info("APScheduler 已完全停止")

    logger.info("应用已关闭")


app = FastAPI(
    title="B2B 销售客户搜索工具",
    description="多平台精准搜索 B2B 企业客户，获取并验证联系方式",
    version="2.1.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key", "Authorization", "X-Request-ID", "X-CSRF-Token"],
)

app.add_middleware(RequestSizeLimitMiddleware)
app.add_middleware(CSRFMiddleware)
app.add_middleware(APIKeyMiddleware)
app.add_middleware(AuditMiddleware)
app.add_middleware(RequestIDMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

static_dir = Path(__file__).parent / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

templates_dir = Path(__file__).parent / "templates"
templates_dir.mkdir(exist_ok=True)
jinja_env = Environment(
    loader=FileSystemLoader(str(templates_dir)),
    autoescape=select_autoescape(["html", "xml"]),
)
templates = Jinja2Templates(directory=str(templates_dir))
templates.env = jinja_env

app.include_router(search_router.router, prefix="/api/search", tags=["搜索"])
app.include_router(leads_router.router, prefix="/api/leads", tags=["线索管理"])
app.include_router(export_router.router, prefix="/api/export", tags=["导出"])
app.include_router(verification_router.router, prefix="/api/verification", tags=["验证"])
app.include_router(dashboard_router.router, prefix="/api/dashboard", tags=["看板"])
app.include_router(tools_router.router, prefix="/api/tools", tags=["工具系统"])
app.include_router(follow_ups_router.router, prefix="/api/follow-ups", tags=["线索跟进"])
app.include_router(batch_search_router.router, prefix="/api/batch-search", tags=["批量搜索"])
app.include_router(insight_router.router, prefix="/api/insight", tags=["行业洞察"])
app.include_router(competitive_router.router, prefix="/api/competitive", tags=["竞争情报"])
app.include_router(recommendation_router.router, prefix="/api/recommendation", tags=["AI推荐"])
app.include_router(outreach_router.router, prefix="/api/outreach", tags=["触达话术"])
app.include_router(analytics_router.router, prefix="/api/analytics", tags=["漏斗分析"])
app.include_router(monitor_router.router, prefix="/api/monitor", tags=["变更监控"])
app.include_router(triggers_router.router, prefix="/api/triggers", tags=["搜索触发"])
app.include_router(notifications_router.router, prefix="/api/notifications", tags=["通知推送"])
app.include_router(health_router.router, prefix="/health", tags=["健康检查"])


@app.exception_handler(AuthError)
async def auth_error_handler(request, exc: AuthError):
    return JSONResponse(status_code=401, content={"success": False, "message": exc.message})


@app.exception_handler(InputValidationError)
async def input_validation_error_handler(request, exc: InputValidationError):
    return JSONResponse(status_code=422, content=exc.to_dict())


@app.exception_handler(NotFoundError)
async def not_found_error_handler(request, exc: NotFoundError):
    return JSONResponse(status_code=404, content=exc.to_dict())


@app.exception_handler(ConflictError)
async def conflict_error_handler(request, exc: ConflictError):
    return JSONResponse(status_code=409, content=exc.to_dict())


@app.exception_handler(RateLimitError)
async def rate_limit_handler(request, exc: RateLimitError):
    return JSONResponse(status_code=429, content={"success": False, "message": "请求过于频繁，请稍后重试"})


@app.exception_handler(PlatformError)
async def platform_error_handler(request, exc: PlatformError):
    return JSONResponse(status_code=502, content={"success": False, "message": exc.message})


@app.exception_handler(ParseError)
async def parse_error_handler(request, exc: ParseError):
    return JSONResponse(status_code=500, content={"success": False, "message": f"数据解析失败: {exc.message}"})


@app.exception_handler(LeadMinerError)
async def leadminer_error_handler(request, exc: LeadMinerError):
    return JSONResponse(status_code=500, content={"success": False, "message": exc.message})


def setup_scheduler():
    """设置 APScheduler 定时任务"""
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.triggers.cron import CronTrigger
    global scheduler

    scheduler = AsyncIOScheduler()

    from app.config import settings
    from app.scheduler_jobs import auto_verify_leads, monitor_company_status, refresh_contacts

    if settings.SCHEDULER_AUTO_VERIFY:
        scheduler.add_job(
            auto_verify_leads,
            CronTrigger(hour=2, minute=0),
            id="auto_verify_leads",
            name="自动验证线索",
            replace_existing=True,
        )
        logger.info("定时任务: 自动验证线索 已启用")

    if settings.SCHEDULER_STATUS_MONITOR:
        scheduler.add_job(
            monitor_company_status,
            CronTrigger(day_of_week="mon", hour=9),
            id="monitor_company_status",
            name="企业状态监控",
            replace_existing=True,
        )
        logger.info("定时任务: 企业状态监控 已启用")

    if settings.SCHEDULER_CONTACT_REFRESH:
        scheduler.add_job(
            refresh_contacts,
            CronTrigger(day=1, hour=3),
            id="refresh_contacts",
            name="联系人刷新",
            replace_existing=True,
        )
        logger.info("定时任务: 联系人刷新 已启用")

    scheduler.start()
    logger.info("APScheduler 已启动（所有定时任务默认关闭，可在 .env 中开启）")


@app.get("/health")
async def health_check_legacy():
    """旧版健康检查（兼容保留，重定向到新健康检查路由）"""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/health/live")


@app.get("/metrics")
async def metrics_endpoint():
    """Prometheus 指标端点"""
    from app.metrics import get_metrics_output
    data, content_type = get_metrics_output()
    return Response(content=data, media_type=content_type)


@app.get("/")
async def index(request: Request):
    return templates.TemplateResponse(name="search.html", request=request)


@app.get("/leads")
async def leads_page(request: Request):
    return templates.TemplateResponse(name="leads.html", request=request)


@app.get("/dashboard")
async def dashboard_page(request: Request):
    return templates.TemplateResponse(name="dashboard.html", request=request)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=settings.DEBUG,
    )
