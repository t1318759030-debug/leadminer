"""
数据看板 API
"""

from fastapi import APIRouter
from loguru import logger
from datetime import datetime

from app.database import SessionLocal
from app.models.company import Company
from app.models.contact import Contact
from app.models.lead_stage import LeadStage, LEAD_STAGES
from app.models.search_history import SearchHistory

router = APIRouter()


@router.get("/stats")
async def dashboard_stats():
    """看板统计数据"""
    from sqlalchemy import func
    db = SessionLocal()
    try:
        companies = db.query(Company).count()
        contacts = db.query(Contact).count()
        leads = db.query(LeadStage).count()
        searches = db.query(SearchHistory).count()

        stage_rows = db.query(
            LeadStage.stage, func.count(LeadStage.id)
        ).group_by(LeadStage.stage).all()
        stage_dist = {stage: 0 for stage in LEAD_STAGES}
        for stage, count in stage_rows:
            stage_dist[stage] = count

        # 最近搜索
        recent = db.query(SearchHistory).order_by(SearchHistory.searched_at.desc()).limit(5).all()
        recent_searches = []
        for h in recent:
            recent_searches.append({
                "keywords": h.keywords,
                "result_count": h.result_count,
                "searched_at": h.searched_at.strftime("%m-%d %H:%M") if h.searched_at else "",
            })

        # 最近企业
        recent_co = db.query(Company).order_by(Company.created_at.desc()).limit(10).all()
        recent_companies = []
        for c in recent_co:
            recent_companies.append({
                "name": c.name,
                "industry": c.industry or "",
                "address": c.address or c.province or "",
                "source_platform": c.source_platform or "",
                "created_at": c.created_at.strftime("%m-%d %H:%M") if c.created_at else "",
            })

        return {
            "success": True,
            "companies": companies,
            "contacts": contacts,
            "leads": leads,
            "searches": searches,
            "stage_distribution": stage_dist,
            "recent_searches": recent_searches,
            "recent_companies": recent_companies,
        }
    finally:
        db.close()


@router.get("/charts/search-trend")
async def search_trend_chart():
    """最近 30 天搜索量趋势（单查询优化）"""
    from datetime import datetime, timedelta
    from sqlalchemy import func
    db = SessionLocal()
    try:
        cutoff = datetime.now() - timedelta(days=30)
        rows = db.query(
            func.date(SearchHistory.searched_at),
            func.count(SearchHistory.id),
        ).filter(
            SearchHistory.searched_at >= cutoff
        ).group_by(
            func.date(SearchHistory.searched_at)
        ).all()

        count_map = {r[0]: r[1] for r in rows}

        days = []
        counts = []
        for i in range(29, -1, -1):
            day = datetime.now() - timedelta(days=i)
            date_str = day.strftime("%Y-%m-%d")
            days.append(day.strftime("%m-%d"))
            counts.append(count_map.get(date_str, 0))

        return {"labels": days, "data": counts}
    finally:
        db.close()


@router.get("/charts/industry-dist")
async def industry_distribution():
    """行业分布"""
    from sqlalchemy import func
    db = SessionLocal()
    try:
        rows = db.query(Company.industry, func.count(Company.id)).filter(
            Company.industry.isnot(None),
            Company.industry != "",
        ).group_by(Company.industry).order_by(func.count(Company.id).desc()).limit(10).all()
        return {
            "labels": [r[0] for r in rows],
            "data": [r[1] for r in rows],
        }
    finally:
        db.close()


@router.get("/charts/funnel")
async def conversion_funnel():
    """转化漏斗"""
    from sqlalchemy import func
    db = SessionLocal()
    try:
        rows = db.query(
            LeadStage.stage, func.count(LeadStage.id)
        ).group_by(LeadStage.stage).all()
        funnel = {stage: 0 for stage in LEAD_STAGES}
        for stage, count in rows:
            funnel[stage] = count
        return funnel
    finally:
        db.close()