"""
触达话术分析服务
从 outreach_generator.py 拆分：效果统计、草稿优化、状态管理
"""

from loguru import logger
from sqlalchemy import func, case

from app.database import SessionLocal
from app.models.outreach import OutreachDraft, OUTREACH_STATUS_LABELS
from app.services.outreach_constants import REFINE_FEEDBACK_MAP
from app.utils import utcnow


class OutreachAnalyticsService:
    """触达话术分析与管理服务"""

    def __init__(self):
        # 延迟导入，避免循环依赖
        from app.services.outreach_generator import outreach_generator_service
        self._generator = outreach_generator_service

    async def refine_draft(self, draft_id: int, feedback: str, feedback_type: str | None = None) -> dict:
        """根据反馈优化草稿

        Args:
            draft_id: 草稿 ID
            feedback: 用户反馈
            feedback_type: 结构化反馈类型 too_long/too_formal/too_generic/missing_value_prop

        Returns:
            dict: 包含 success/content 或 success=False
        """
        db = SessionLocal()
        try:
            draft = db.query(OutreachDraft).filter(OutreachDraft.id == draft_id).first()
            if not draft:
                return {"success": False, "message": "草稿不存在"}

            refine_instruction = self._build_refine_instruction(feedback, feedback_type)
            prompt = (
                f"请根据以下反馈优化话术草稿：\n\n"
                f"原始话术：{draft.content}\n\n"
                f"优化要求：{refine_instruction}\n\n"
                f"请直接返回优化后的话术，不要解释。"
            )
            content = await self._generator._call_llm(prompt)
            if content is None:
                return {"success": False, "message": "优化失败，请稍后重试"}

            draft.content = content
            db.commit()
            return {"success": True, "content": content, "draft_id": draft.id}
        except Exception as e:
            logger.error(f"优化草稿失败: {e}")
            return {"success": False, "message": f"优化失败: {e}"}
        finally:
            db.close()

    def update_draft_status(self, draft_id: int, status: str) -> dict:
        """更新话术状态

        Args:
            draft_id: 草稿 ID
            status: 新状态 draft/sent/replied/converted/failed

        Returns:
            dict: 包含 success 或 success=False
        """
        if status not in OUTREACH_STATUS_LABELS:
            return {"success": False, "message": f"无效状态，可选: {', '.join(OUTREACH_STATUS_LABELS.keys())}"}

        db = SessionLocal()
        try:
            draft = db.query(OutreachDraft).filter(OutreachDraft.id == draft_id).first()
            if not draft:
                return {"success": False, "message": "草稿不存在"}

            draft.status = status
            if status == "sent":
                draft.sent_at = utcnow()
            elif status == "replied":
                draft.replied_at = utcnow()
                draft.effectiveness_score = self._calc_effectiveness_score(draft)

            db.commit()
            return {"success": True, "draft_id": draft.id, "status": status}
        except Exception as e:
            logger.error(f"更新话术状态失败: {e}")
            db.rollback()
            return {"success": False, "message": f"更新失败: {e}"}
        finally:
            db.close()

    def get_effectiveness_stats(self) -> dict:
        """获取话术效果统计

        Returns:
            dict: 按类型和行业统计的效果数据
        """
        db = SessionLocal()
        try:
            total = db.query(func.count(OutreachDraft.id)).scalar() or 0
            sent = db.query(func.count(OutreachDraft.id)).filter(OutreachDraft.status != "draft").scalar() or 0
            replied = db.query(func.count(OutreachDraft.id)).filter(OutreachDraft.status == "replied").scalar() or 0
            converted = db.query(func.count(OutreachDraft.id)).filter(OutreachDraft.status == "converted").scalar() or 0

            by_type = self._calc_stats_by_type(db)
            avg_score = db.query(func.avg(OutreachDraft.effectiveness_score)).filter(
                OutreachDraft.effectiveness_score > 0
            ).scalar()

            return {
                "total": total,
                "sent": sent,
                "replied": replied,
                "converted": converted,
                "reply_rate": round(replied / sent, 3) if sent > 0 else 0,
                "conversion_rate": round(converted / sent, 3) if sent > 0 else 0,
                "avg_effectiveness_score": round(float(avg_score), 1) if avg_score else 0,
                "by_type": by_type,
            }
        except Exception as e:
            logger.error(f"获取效果统计失败: {e}")
            return {"error": str(e)}
        finally:
            db.close()

    def get_best_performing_templates(self, outreach_type: str | None = None) -> list[dict]:
        """获取最佳表现模板

        Args:
            outreach_type: 话术类型过滤，None 表示所有类型

        Returns:
            list[dict]: 按效果评分排序的模板列表
        """
        db = SessionLocal()
        try:
            query = db.query(OutreachDraft).filter(
                OutreachDraft.effectiveness_score > 0
            ).order_by(OutreachDraft.effectiveness_score.desc())

            if outreach_type:
                query = query.filter(OutreachDraft.type == outreach_type)

            drafts = query.limit(20).all()
            return [self._generator._draft_to_dict(d) for d in drafts]
        except Exception as e:
            logger.error(f"获取最佳模板失败: {e}")
            return []
        finally:
            db.close()

    def _build_refine_instruction(self, feedback: str, feedback_type: str | None) -> str:
        """构建优化指令"""
        if feedback_type and feedback_type in REFINE_FEEDBACK_MAP:
            return f"{REFINE_FEEDBACK_MAP[feedback_type]}。用户补充：{feedback}"
        return feedback

    def _calc_effectiveness_score(self, draft: OutreachDraft) -> float:
        """计算话术效果评分（0-100）"""
        score = 0.0
        if draft.status == "replied":
            score += 40.0
        elif draft.status == "converted":
            score += 80.0

        if draft.sent_at and draft.replied_at:
            hours = (draft.replied_at - draft.sent_at).total_seconds() / 3600
            if hours <= 24:
                score += 20.0
            elif hours <= 72:
                score += 10.0

        return min(score, 100.0)

    def _calc_stats_by_type(self, db) -> dict:
        """按话术类型统计效果（单次分组查询）"""
        rows = db.query(
            OutreachDraft.type,
            func.count(OutreachDraft.id).label("total"),
            func.sum(case((OutreachDraft.status != "draft", 1), else_=0)).label("sent"),
            func.sum(case((OutreachDraft.status == "replied", 1), else_=0)).label("replied"),
            func.avg(case((OutreachDraft.effectiveness_score > 0, OutreachDraft.effectiveness_score), else_=None)).label("avg_score"),
        ).group_by(OutreachDraft.type).all()

        result = {}
        for r in rows:
            sent_val = int(r.sent or 0)
            replied_val = int(r.replied or 0)
            result[r.type] = {
                "total": r.total,
                "sent": sent_val,
                "replied": replied_val,
                "reply_rate": round(replied_val / sent_val, 3) if sent_val > 0 else 0,
                "avg_score": round(float(r.avg_score), 1) if r.avg_score else 0,
            }
        return result


outreach_analytics_service = OutreachAnalyticsService()
