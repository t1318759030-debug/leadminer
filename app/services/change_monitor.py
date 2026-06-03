"""
企业变更监控服务
检测企业关键字段变更并记录，支持显著性评分和语义分析
"""

import asyncio
from datetime import datetime, timedelta
from typing import Optional
from loguru import logger

from app.database import SessionLocal
from app.models.company import Company
from app.models.change_monitor import CompanyWatch, ChangeRecord, DEFAULT_WATCH_FIELDS
from app.services.common.change_analysis import calc_change_significance, semantic_diff
from app.utils import utcnow

MAX_CONCURRENT_CHECKS = 5


class ChangeMonitorService:
    """企业变更监控服务"""

    async def watch_company(
        self, company_id: int, watch_fields: Optional[list[str]] = None
    ) -> dict:
        """开始监控企业

        Args:
            company_id: 企业ID
            watch_fields: 监控字段列表，默认使用 DEFAULT_WATCH_FIELDS
        """
        db = SessionLocal()
        try:
            company = db.query(Company).filter(Company.id == company_id).first()
            if not company:
                return {"success": False, "message": "企业不存在"}

            existing = db.query(CompanyWatch).filter(
                CompanyWatch.company_id == company_id,
                CompanyWatch.is_active == True,
            ).first()
            if existing:
                return {"success": True, "company_id": company_id, "message": "已在监控中"}

            fields = watch_fields or DEFAULT_WATCH_FIELDS
            snapshot = self._take_snapshot(company, fields)

            watch = CompanyWatch(
                company_id=company_id,
                watch_fields=fields,
                last_snapshot=snapshot,
                is_active=True,
            )
            db.add(watch)
            db.commit()
            return {"success": True, "company_id": company_id}
        except Exception as e:
            db.rollback()
            logger.error(f"开始监控企业失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def unwatch_company(self, company_id: int) -> dict:
        """停止监控企业

        Args:
            company_id: 企业ID
        """
        db = SessionLocal()
        try:
            watch = db.query(CompanyWatch).filter(
                CompanyWatch.company_id == company_id,
                CompanyWatch.is_active == True,
            ).first()
            if not watch:
                return {"success": False, "message": "未找到活跃监控"}

            watch.is_active = False
            watch.updated_at = utcnow()
            db.commit()
            return {"success": True, "company_id": company_id}
        except Exception as e:
            db.rollback()
            logger.error(f"停止监控失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def check_changes(self, company_id: Optional[int] = None) -> list[dict]:
        """检测变更

        Args:
            company_id: 指定企业ID，为空则检查所有
        """
        db = SessionLocal()
        try:
            query = db.query(CompanyWatch).filter(CompanyWatch.is_active == True)
            if company_id:
                query = query.filter(CompanyWatch.company_id == company_id)

            watches = query.all()
            all_changes = []
            for watch in watches:
                all_changes.extend(self._check_single_watch(watch, db))

            db.commit()
            if all_changes:
                await self._notify_changes(all_changes)
            return all_changes
        except Exception as e:
            db.rollback()
            logger.error(f"检测变更失败: {e}")
            return []
        finally:
            db.close()

    async def check_all_changes(self) -> dict:
        """批量检测所有监控企业的变更（并发，最多 MAX_CONCURRENT_CHECKS 个）"""
        db = SessionLocal()
        try:
            watches = db.query(CompanyWatch).filter(CompanyWatch.is_active == True).all()
            watch_ids = [w.company_id for w in watches]
        finally:
            db.close()

        semaphore = asyncio.Semaphore(MAX_CONCURRENT_CHECKS)

        async def _limited_check(cid: int) -> list[dict]:
            async with semaphore:
                return await self.check_changes(company_id=cid)

        results = await asyncio.gather(
            *[_limited_check(cid) for cid in watch_ids],
            return_exceptions=True,
        )

        all_changes = [r for res in results if isinstance(res, list) for r in res]
        high_sig = [c for c in all_changes if c.get("significance", 0) >= 0.7]

        return {
            "total_changes": len(all_changes),
            "high_significance_changes": len(high_sig),
            "companies_checked": len(watch_ids),
            "changes": all_changes,
        }

    async def get_change_trend(self, days: int = 30) -> dict:
        """获取变更趋势统计，按天统计变更数量和显著性分布

        Args:
            days: 统计天数
        """
        db = SessionLocal()
        try:
            since = utcnow() - timedelta(days=days)
            records = (
                db.query(ChangeRecord)
                .filter(ChangeRecord.detected_at >= since)
                .order_by(ChangeRecord.detected_at.asc())
                .all()
            )

            daily: dict[str, dict] = {}
            for r in records:
                day_key = r.detected_at.strftime("%Y-%m-%d") if r.detected_at else "unknown"
                if day_key not in daily:
                    daily[day_key] = {"total": 0, "high": 0, "medium": 0, "low": 0}
                daily[day_key]["total"] += 1
                sig = r.significance or 0.0
                bucket = "high" if sig >= 0.7 else ("medium" if sig >= 0.4 else "low")
                daily[day_key][bucket] += 1

            trend = [{"date": k, **v} for k, v in sorted(daily.items())]
            return {"days": days, "total_changes": len(records), "trend": trend}
        finally:
            db.close()

    async def get_watched_companies(self) -> list[dict]:
        """获取监控列表"""
        db = SessionLocal()
        try:
            watches = db.query(CompanyWatch).filter(CompanyWatch.is_active == True).all()
            result = []
            for w in watches:
                company = db.query(Company).filter(Company.id == w.company_id).first()
                result.append({
                    "id": w.id,
                    "company_id": w.company_id,
                    "company_name": company.name if company else "未知",
                    "watch_fields": w.watch_fields,
                    "created_at": str(w.created_at) if w.created_at else None,
                })
            return result
        finally:
            db.close()

    async def get_change_history(self, company_id: int, limit: int = 20) -> list[dict]:
        """获取变更历史

        Args:
            company_id: 企业ID
            limit: 返回条数上限
        """
        db = SessionLocal()
        try:
            records = (
                db.query(ChangeRecord)
                .filter(ChangeRecord.company_id == company_id)
                .order_by(ChangeRecord.detected_at.desc())
                .limit(limit)
                .all()
            )
            return [self._record_to_dict(r) for r in records]
        finally:
            db.close()

    def _check_single_watch(self, watch: CompanyWatch, db) -> list[dict]:
        """检测单个监控项的变更"""
        company = db.query(Company).filter(Company.id == watch.company_id).first()
        if not company:
            return []

        new_snapshot = self._take_snapshot(company, watch.watch_fields)
        diffs = self._diff_snapshot(watch.last_snapshot or {}, new_snapshot)

        changes = []
        for diff in diffs:
            field = diff["field_name"]
            old_val = diff["old_value"]
            new_val = diff["new_value"]
            sig = calc_change_significance(field, old_val, new_val)
            sem = semantic_diff(field, old_val, new_val)

            record = ChangeRecord(
                company_id=watch.company_id,
                field_name=field,
                old_value=old_val,
                new_value=new_val,
                significance=sig,
                semantic_detail=sem,
            )
            db.add(record)
            changes.append({
                "company_id": watch.company_id,
                "company_name": company.name,
                "field_name": field,
                "old_value": old_val,
                "new_value": new_val,
                "significance": round(sig, 3),
                "semantic_detail": sem,
            })

        if diffs:
            watch.last_snapshot = new_snapshot
            watch.updated_at = utcnow()

        return changes

    def _take_snapshot(self, company: Company, fields: list[str]) -> dict:
        """拍摄字段快照"""
        return {
            f: (str(v) if v is not None else None)
            for f in fields
            for v in [getattr(company, f, None)]
        }

    def _diff_snapshot(self, old_snapshot: dict, new_snapshot: dict) -> list[dict]:
        """对比两个快照，返回变更列表"""
        return [
            {"field_name": k, "old_value": old_snapshot.get(k), "new_value": new_snapshot.get(k)}
            for k in old_snapshot
            if old_snapshot.get(k) != new_snapshot.get(k) and new_snapshot.get(k) is not None
        ]

    def _record_to_dict(self, r: ChangeRecord) -> dict:
        """将变更记录转为字典"""
        return {
            "id": r.id,
            "company_id": r.company_id,
            "field_name": r.field_name,
            "old_value": r.old_value,
            "new_value": r.new_value,
            "significance": r.significance,
            "semantic_detail": r.semantic_detail,
            "detected_at": str(r.detected_at) if r.detected_at else None,
        }

    async def _notify_changes(self, changes: list[dict]) -> None:
        """变更通知（按企业合并，高显著性优先）"""
        try:
            from app.services.notification import notification_service
            grouped = self._group_changes_by_company(changes)
            for company_name, company_changes in grouped.items():
                high_sig = [c for c in company_changes if c.get("significance", 0) >= 0.7]
                if not high_sig:
                    high_sig = company_changes[:3]
                summaries = [
                    f"{c['field_name']}: {c['old_value']} → {c['new_value']}"
                    for c in high_sig[:5]
                ]
                await notification_service.notify(
                    event_type="company_change",
                    title=f"企业变更: {company_name}",
                    content="\n".join(summaries),
                    data={"changes": high_sig},
                )
        except Exception as e:
            logger.warning(f"发送变更通知失败: {e}")

    def _group_changes_by_company(self, changes: list[dict]) -> dict[str, list[dict]]:
        """按企业名称分组变更"""
        grouped: dict[str, list[dict]] = {}
        for c in changes:
            name = c.get("company_name", "未知")
            grouped.setdefault(name, []).append(c)
        return grouped


change_monitor_service = ChangeMonitorService()
