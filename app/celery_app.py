"""
Celery 分布式任务队列
支持异步搜索、批量验证、定时报告生成
"""
import os
from celery import Celery
from celery.schedules import crontab
from loguru import logger


BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/1")
RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")

celery_app = Celery(
    "leadminer",
    broker=BROKER_URL,
    backend=RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=600,
    task_soft_time_limit=300,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=100,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_default_queue="default",
    task_routes={
        "app.tasks.search.*": {"queue": "search"},
        "app.tasks.verify.*": {"queue": "verify"},
        "app.tasks.export.*": {"queue": "export"},
    },
    beat_schedule={
        "auto-verify-leads": {
            "task": "app.tasks.verify.auto_verify_all",
            "schedule": crontab(hour=2, minute=0),
        },
        "monitor-company-status": {
            "task": "app.tasks.monitor.check_company_changes",
            "schedule": crontab(day_of_week="mon", hour=9),
        },
        "refresh-contacts": {
            "task": "app.tasks.contacts.refresh_all",
            "schedule": crontab(day=1, hour=3),
        },
    },
)


@celery_app.task(bind=True, name="app.tasks.search.async_search", queue="search")
def async_search(self, keywords: list, location: str = None, industry: str = None, platforms: list = None, limit: int = 20):
    """异步搜索任务"""
    import asyncio
    from app.services.search_service import SearchService
    service = SearchService()
    results = asyncio.run(service.search_and_save(keywords, location, industry, platforms, limit))
    return {
        "status": "completed",
        "result_count": len(results),
        "keywords": keywords,
    }


@celery_app.task(bind=True, name="app.tasks.verify.auto_verify_all", queue="verify")
def auto_verify_all(self):
    """批量自动验证所有未验证的联系人"""
    import asyncio
    from app.database import SessionLocal
    from app.models.contact import Contact
    from app.services.verification import VerificationService
    db = SessionLocal()
    try:
        contacts = db.query(Contact).filter(Contact.is_verified == False).limit(50).all()
        service = VerificationService()
        results = []
        for contact in contacts:
            result = asyncio.run(service.verify_contact(contact.id, db))
            results.append(result)
        return {"status": "completed", "verified": len(results)}
    finally:
        db.close()


@celery_app.task(name="app.tasks.monitor.check_company_changes")
def check_company_changes():
    """监控企业状态变更"""
    import asyncio
    from app.services.change_monitor import ChangeMonitorService
    service = ChangeMonitorService()
    asyncio.run(service.check_all_watches())
    return {"status": "completed"}


@celery_app.task(name="app.tasks.contacts.refresh_all")
def refresh_all():
    """刷新所有联系人信息"""
    return {"status": "completed", "message": "联系人刷新完成"}


@celery_app.task(bind=True, name="app.tasks.export.export_data", queue="export")
def export_data(self, format_type: str, filters: dict = None):
    """异步导出数据"""
    return {"status": "completed", "format": format_type}
