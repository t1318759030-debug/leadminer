"""
健康检查 API 路由
提供存活探针、就绪探针和详细状态检查
"""

import platform
import psutil
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from loguru import logger

from app.config import settings
from app.database import check_db_health, check_async_db_health, get_pool_stats

router = APIRouter()


@router.get("/live")
async def liveness_probe():
    """存活探针（轻量检查）

    Kubernetes liveness probe 使用。
    只要进程在运行就返回 OK，不做任何外部依赖检查。
    """
    return {"status": "alive", "environment": settings.ENVIRONMENT}


@router.get("/ready")
async def readiness_probe():
    """就绪探针（检查外部依赖）

    Kubernetes readiness probe 使用。
    检查数据库、适配器、LLM 连接是否正常。
    任一依赖不健康则返回 503。
    """
    checks: dict = {}
    all_healthy = True

    db_health = check_db_health()
    checks["database"] = db_health
    if db_health.get("status") != "healthy":
        all_healthy = False

    adapter_health = _check_adapters()
    checks["adapters"] = adapter_health
    if adapter_health.get("status") != "healthy":
        all_healthy = False

    llm_health = _check_llm()
    checks["llm"] = llm_health

    status_code = 200 if all_healthy else 503
    result = {
        "status": "ready" if all_healthy else "not_ready",
        "environment": settings.ENVIRONMENT,
        "checks": checks,
    }
    return JSONResponse(content=result, status_code=status_code)


@router.get("/detail")
async def detail_probe():
    """详细状态（含内存、连接池、适配器状态）

    用于运维监控面板，返回系统完整状态。
    """
    db_health = check_db_health()
    pool_stats = get_pool_stats()

    memory = _get_memory_info()

    adapter_health = _check_adapters()
    llm_health = _check_llm()

    return {
        "status": "ok" if db_health.get("status") == "healthy" else "degraded",
        "environment": settings.ENVIRONMENT,
        "version": "2.0.0",
        "system": {
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "cpu_count": psutil.cpu_count(),
            "memory": memory,
        },
        "database": db_health,
        "pool_stats": pool_stats,
        "adapters": adapter_health,
        "llm": llm_health,
    }


def _check_adapters() -> dict:
    """检查平台适配器状态"""
    try:
        from app.adapters.registry import registry
        available = registry.get_available()
        all_adapters = registry.get_all()
        return {
            "status": "healthy" if available else "degraded",
            "total": len(all_adapters),
            "available": len(available),
            "names": [a.name for a in available],
        }
    except Exception as e:
        logger.error(f"适配器健康检查失败: {e}")
        return {"status": "unhealthy", "error": str(e)}


def _check_llm() -> dict:
    """检查 LLM 提供商状态"""
    try:
        from app.llm.providers import router as llm_router
        providers = llm_router.available_providers
        return {
            "status": "healthy" if providers else "degraded",
            "providers": providers,
            "default": llm_router.default_provider,
        }
    except Exception as e:
        logger.error(f"LLM 健康检查失败: {e}")
        return {"status": "unhealthy", "error": str(e)}


def _get_memory_info() -> dict:
    """获取内存使用信息"""
    try:
        process = psutil.Process()
        mem_info = process.memory_info()
        return {
            "rss_mb": round(mem_info.rss / 1024 / 1024, 2),
            "vms_mb": round(mem_info.vms / 1024 / 1024, 2),
            "system_total_mb": round(psutil.virtual_memory().total / 1024 / 1024, 2),
            "system_available_mb": round(psutil.virtual_memory().available / 1024 / 1024, 2),
            "system_percent": psutil.virtual_memory().percent,
        }
    except Exception as e:
        return {"error": str(e)}
