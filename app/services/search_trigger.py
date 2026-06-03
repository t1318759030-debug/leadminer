"""
搜索触发规则服务
根据条件自动执行搜索，支持条件过滤、去重和调度集成
"""

from datetime import datetime
from typing import Optional
from loguru import logger
from fuzzywuzzy import fuzz

from app.database import SessionLocal
from app.models.search_trigger import SearchTrigger
from app.services.search_service import search_service
from app.services.common.capital_parser import parse_capital
from app.utils import utcnow

DEDUP_THRESHOLD = 85
SCHEDULE_MAP = {
    "daily": {"hour": 9, "minute": 0},
    "weekly": {"day_of_week": "mon", "hour": 9, "minute": 0},
    "monthly": {"day": 1, "hour": 9, "minute": 0},
}


class SearchTriggerService:
    """搜索触发规则服务"""

    async def create_trigger(
        self,
        name: str,
        keywords: list[str],
        location: Optional[str] = None,
        industry: Optional[str] = None,
        conditions: Optional[dict] = None,
    ) -> dict:
        """创建搜索触发规则

        Args:
            name: 规则名称
            keywords: 搜索关键词列表
            location: 地区筛选
            industry: 行业筛选
            conditions: 触发条件

        Returns:
            创建结果
        """
        db = SessionLocal()
        try:
            trigger = SearchTrigger(
                name=name,
                keywords=keywords,
                location=location,
                industry=industry,
                conditions=conditions or {},
            )
            db.add(trigger)
            db.commit()
            db.refresh(trigger)
            return {"success": True, "id": trigger.id, "name": trigger.name, "keywords": trigger.keywords}
        except Exception as e:
            db.rollback()
            logger.error(f"创建触发规则失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def delete_trigger(self, trigger_id: int) -> dict:
        """删除触发规则"""
        db = SessionLocal()
        try:
            trigger = db.query(SearchTrigger).filter(SearchTrigger.id == trigger_id).first()
            if not trigger:
                return {"success": False, "message": "触发规则不存在"}

            self._unschedule(trigger_id)
            db.delete(trigger)
            db.commit()
            return {"success": True, "id": trigger_id}
        except Exception as e:
            db.rollback()
            logger.error(f"删除触发规则失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def get_triggers(self, active_only: bool = False) -> list[dict]:
        """获取触发规则列表"""
        db = SessionLocal()
        try:
            query = db.query(SearchTrigger)
            if active_only:
                query = query.filter(SearchTrigger.is_active == True)
            triggers = query.order_by(SearchTrigger.created_at.desc()).all()
            return [self._trigger_to_dict(t) for t in triggers]
        finally:
            db.close()

    async def evaluate_triggers(self) -> list[dict]:
        """评估所有活跃触发规则"""
        db = SessionLocal()
        try:
            triggers = db.query(SearchTrigger).filter(SearchTrigger.is_active == True).all()
            results = []
            for trigger in triggers:
                try:
                    results.append(await self._execute_trigger(trigger, db))
                except Exception as e:
                    logger.error(f"执行触发器 {trigger.name} 失败: {e}")
                    results.append({"name": trigger.name, "success": False, "message": str(e)})
            return results
        finally:
            db.close()

    async def run_trigger(self, trigger_id: int) -> dict:
        """手动执行指定触发器"""
        db = SessionLocal()
        try:
            trigger = db.query(SearchTrigger).filter(SearchTrigger.id == trigger_id).first()
            if not trigger:
                return {"success": False, "message": "触发规则不存在"}
            return await self._execute_trigger(trigger, db)
        finally:
            db.close()

    async def schedule_trigger(self, trigger_id: int, schedule: str) -> dict:
        """将触发器注册到 APScheduler

        Args:
            trigger_id: 触发器ID
            schedule: daily/weekly/monthly

        Returns:
            操作结果
        """
        if schedule not in SCHEDULE_MAP:
            return {"success": False, "message": f"不支持的调度频率: {schedule}"}

        db = SessionLocal()
        try:
            trigger = db.query(SearchTrigger).filter(SearchTrigger.id == trigger_id).first()
            if not trigger:
                return {"success": False, "message": "触发规则不存在"}

            conditions = trigger.conditions or {}
            conditions["schedule"] = schedule
            trigger.conditions = conditions
            db.commit()

            self._register_scheduler_job(trigger_id, schedule)
            return {"success": True, "trigger_id": trigger_id, "schedule": schedule}
        except Exception as e:
            db.rollback()
            logger.error(f"设置调度失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def get_new_results(self, trigger_id: int) -> dict:
        """获取触发器的新增结果（与上次对比去重后）"""
        db = SessionLocal()
        try:
            trigger = db.query(SearchTrigger).filter(SearchTrigger.id == trigger_id).first()
            if not trigger:
                return {"success": False, "message": "触发规则不存在"}

            results = await search_service.search(
                keywords=trigger.keywords,
                location=trigger.location,
                industry=trigger.industry,
            )
            new_only = self._deduplicate_results(results, trigger.last_results or [])
            return {
                "success": True,
                "trigger_id": trigger_id,
                "total_results": len(results),
                "new_results": len(new_only),
                "results": new_only,
            }
        finally:
            db.close()

    async def _execute_trigger(self, trigger: SearchTrigger, db) -> dict:
        """执行单个触发器，评估条件、过滤、去重"""
        try:
            raw_results = await search_service.search_and_save(
                keywords=trigger.keywords,
                location=trigger.location,
                industry=trigger.industry,
            )

            filtered = self._filter_results(raw_results, trigger.conditions or {})
            new_only = self._deduplicate_results(filtered, trigger.last_results or [])
            result_count = len(new_only)

            trigger.last_run = utcnow()
            trigger.last_result_count = result_count
            trigger.last_results = [r.name for r in filtered if hasattr(r, "name")]

            self._update_consecutive_empty(trigger, result_count)

            if trigger.consecutive_empty_count >= self._get_max_consecutive(trigger):
                trigger.is_active = False
                logger.warning(f"触发器 {trigger.name} 因连续空结果已自动暂停")

            db.commit()
            await self._notify_trigger_result(trigger, result_count, new_only)

            return {
                "name": trigger.name,
                "success": True,
                "result_count": result_count,
                "total_found": len(raw_results),
                "new_only": result_count,
            }
        except Exception as e:
            db.rollback()
            logger.error(f"执行触发器 {trigger.name} 失败: {e}")
            return {"name": trigger.name, "success": False, "message": str(e)}

    def _filter_results(self, results: list, conditions: dict) -> list:
        """根据条件过滤搜索结果"""
        filtered = results
        capital_range = conditions.get("capital_range")
        if capital_range and len(capital_range) == 2:
            filtered = self._filter_by_capital(filtered, capital_range)

        status_filter = conditions.get("status_filter")
        if status_filter:
            filtered = [r for r in filtered if hasattr(r, "status") and r.status in status_filter]

        return filtered

    def _filter_by_capital(self, results: list, capital_range: list) -> list:
        """按注册资本范围过滤（万元）"""
        min_cap, max_cap = capital_range
        filtered = []
        for r in results:
            cap_str = getattr(r, "registered_capital", None)
            if not cap_str:
                continue
            cap_val = parse_capital(str(cap_str))
            if min_cap <= cap_val <= max_cap:
                filtered.append(r)
        return filtered

    def _deduplicate_results(self, new_results: list, last_names: list) -> list:
        """与上次执行结果对比，只返回新增企业（fuzzywuzzy 模糊匹配）"""
        if not last_names:
            return new_results

        new_only = []
        for r in new_results:
            name = getattr(r, "name", "")
            is_dup = any(fuzz.ratio(name, ln) >= DEDUP_THRESHOLD for ln in last_names)
            if not is_dup:
                new_only.append(r)
        return new_only

    def _update_consecutive_empty(self, trigger: SearchTrigger, result_count: int) -> None:
        """更新连续空结果计数"""
        if result_count == 0:
            trigger.consecutive_empty_count = (trigger.consecutive_empty_count or 0) + 1
        else:
            trigger.consecutive_empty_count = 0

    def _get_max_consecutive(self, trigger: SearchTrigger) -> int:
        """获取允许的最大连续空结果次数"""
        return (trigger.conditions or {}).get("max_consecutive_empty", 3)

    def _register_scheduler_job(self, trigger_id: int, schedule: str) -> None:
        """注册 APScheduler 定时任务"""
        try:
            from app.main import scheduler
            if not scheduler:
                logger.warning("APScheduler 未启动，无法注册定时任务")
                return

            from app.scheduler_jobs import run_search_trigger
            from apscheduler.triggers.cron import CronTrigger

            params = SCHEDULE_MAP[schedule]
            scheduler.add_job(
                run_search_trigger,
                CronTrigger(**params),
                id=f"search_trigger_{trigger_id}",
                name=f"搜索触发: {trigger_id}",
                replace_existing=True,
                args=[trigger_id],
            )
            logger.info(f"触发器 {trigger_id} 已注册调度: {schedule}")
        except Exception as e:
            logger.error(f"注册调度任务失败: {e}")

    def _unschedule(self, trigger_id: int) -> None:
        """移除 APScheduler 定时任务"""
        try:
            from app.main import scheduler
            if scheduler:
                scheduler.remove_job(f"search_trigger_{trigger_id}")
        except Exception:
            pass

    async def _notify_trigger_result(
        self, trigger: SearchTrigger, new_count: int, new_results: list
    ) -> None:
        """通知触发器执行结果，低于 min_new_results 阈值时不通知"""
        conditions = trigger.conditions or {}
        min_new = conditions.get("min_new_results", 0)
        if new_count < min_new:
            return

        try:
            from app.services.notification import notification_service
            names = [getattr(r, "name", "未知") for r in new_results[:10]]
            await notification_service.notify(
                event_type="trigger_fired",
                title=f"搜索触发: {trigger.name}",
                content=f"新增 {new_count} 条结果\n" + "\n".join(names),
                data={"trigger_id": trigger.id, "trigger_name": trigger.name, "new_count": new_count},
            )
        except Exception as e:
            logger.warning(f"发送触发通知失败: {e}")

    def _trigger_to_dict(self, t: SearchTrigger) -> dict:
        """将触发器对象转为字典"""
        return {
            "id": t.id,
            "name": t.name,
            "keywords": t.keywords,
            "location": t.location,
            "industry": t.industry,
            "conditions": t.conditions,
            "is_active": t.is_active,
            "last_run": str(t.last_run) if t.last_run else None,
            "last_result_count": t.last_result_count,
            "consecutive_empty_count": t.consecutive_empty_count,
        }


search_trigger_service = SearchTriggerService()
