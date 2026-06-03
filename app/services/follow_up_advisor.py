"""
跟进智能提醒服务
基于线索阶段和跟进历史，推荐跟进时机和行动
"""

from datetime import datetime, timedelta
from loguru import logger

from app.database import SessionLocal
from app.models.company import Company
from app.models.lead_stage import LeadStage, LEAD_STAGE_LABELS
from app.models.follow_up import FollowUp
from app.llm.providers import LLMMessage, router
from app.utils import utcnow


STAGE_FOLLOW_UP_RULES = {
    "new": {"max_hours": 24, "label": "新线索需在24小时内首次联系"},
    "contacted": {"max_days": 3, "label": "已联系需在3天内再次跟进"},
    "interested": {"max_days": 7, "label": "有意向需在1周内报价"},
    "quoted": {"max_days": 3, "label": "已报价需在3天内确认"},
}

INACTIVE_THRESHOLD_DAYS = 30


class FollowUpAdvisorService:
    """跟进智能提醒服务"""

    async def get_pending_reminders(self) -> list[dict]:
        """获取待跟进提醒

        Returns:
            list[dict]: 待跟进提醒列表，包含企业信息、阶段、原因
        """
        db = SessionLocal()
        try:
            leads = db.query(LeadStage).filter(
                LeadStage.stage.notin_(["won", "lost"])
            ).all()
            reminders = []
            for lead in leads:
                reminder = self._check_lead_reminder(db, lead)
                if reminder:
                    reminders.append(reminder)
            reminders.sort(key=lambda x: x.get("urgency", 0), reverse=True)
            return reminders
        except Exception as e:
            logger.error(f"获取待跟进提醒失败: {e}")
            return []
        finally:
            db.close()

    async def suggest_next_action(self, company_id: int) -> dict:
        """推荐下一步行动

        Args:
            company_id: 企业 ID

        Returns:
            dict: 包含 success/action/reason
        """
        db = SessionLocal()
        try:
            company = db.query(Company).filter(Company.id == company_id).first()
            if not company:
                return {"success": False, "message": "企业不存在"}

            lead = db.query(LeadStage).filter(LeadStage.company_id == company_id).first()
            stage = lead.stage if lead else "new"
            follow_ups = db.query(FollowUp).filter(
                FollowUp.company_id == company_id
            ).order_by(FollowUp.created_at.desc()).limit(5).all()

            rule_action = self._get_rule_based_action(stage, follow_ups)
            llm_action = await self._get_llm_action(company, stage, follow_ups)
            action = llm_action if llm_action else rule_action

            return {
                "success": True,
                "company_id": company_id,
                "company_name": company.name,
                "stage": stage,
                "stage_label": LEAD_STAGE_LABELS.get(stage, stage),
                "action": action,
                "last_follow_up": follow_ups[0].content if follow_ups else None,
            }
        except Exception as e:
            logger.error(f"推荐行动失败: {e}")
            return {"success": False, "message": f"推荐失败: {e}"}
        finally:
            db.close()

    async def auto_schedule(self, company_id: int) -> dict:
        """自动安排跟进时间

        Args:
            company_id: 企业 ID

        Returns:
            dict: 包含 success/scheduled_time/reason
        """
        db = SessionLocal()
        try:
            company = db.query(Company).filter(Company.id == company_id).first()
            if not company:
                return {"success": False, "message": "企业不存在"}

            lead = db.query(LeadStage).filter(LeadStage.company_id == company_id).first()
            stage = lead.stage if lead else "new"

            scheduled_time, reason = self._calculate_schedule(stage)
            return {
                "success": True,
                "company_id": company_id,
                "company_name": company.name,
                "stage": stage,
                "scheduled_time": scheduled_time.strftime("%Y-%m-%d %H:%M"),
                "reason": reason,
            }
        except Exception as e:
            logger.error(f"自动安排失败: {e}")
            return {"success": False, "message": f"安排失败: {e}"}
        finally:
            db.close()

    def _check_lead_reminder(self, db, lead: LeadStage) -> dict | None:
        """检查单个线索是否需要提醒

        Args:
            db: 数据库会话
            lead: 线索阶段记录

        Returns:
            dict|None: 提醒信息或 None
        """
        stage = lead.stage
        if stage not in STAGE_FOLLOW_UP_RULES:
            return None

        company = db.query(Company).filter(Company.id == lead.company_id).first()
        if not company:
            return None

        last_fu = db.query(FollowUp).filter(
            FollowUp.company_id == lead.company_id
        ).order_by(FollowUp.created_at.desc()).first()

        now = utcnow()
        rule = STAGE_FOLLOW_UP_RULES[stage]

        if last_fu is None:
            if stage == "new":
                elapsed_hours = (now - lead.created_at).total_seconds() / 3600 if lead.created_at else 999
                if elapsed_hours > rule["max_hours"]:
                    return self._build_reminder(company, lead, rule["label"], urgency=90)
            else:
                return self._build_reminder(company, lead, f"阶段[{LEAD_STAGE_LABELS.get(stage, stage)}]尚无跟进记录", urgency=70)

        days_since = (now - last_fu.created_at).days if last_fu.created_at else 999

        if days_since >= INACTIVE_THRESHOLD_DAYS:
            return self._build_reminder(company, lead, f"超过{INACTIVE_THRESHOLD_DAYS}天无跟进，需激活", urgency=95)

        max_days = rule.get("max_days")
        if max_days and days_since > max_days:
            return self._build_reminder(company, lead, rule["label"], urgency=80)

        max_hours = rule.get("max_hours")
        if max_hours:
            elapsed_hours = (now - last_fu.created_at).total_seconds() / 3600 if last_fu.created_at else 999
            if elapsed_hours > max_hours:
                return self._build_reminder(company, lead, rule["label"], urgency=85)

        return None

    def _build_reminder(self, company, lead, reason: str, urgency: int = 50) -> dict:
        """构建提醒字典"""
        return {
            "company_id": company.id,
            "company_name": company.name,
            "stage": lead.stage,
            "stage_label": LEAD_STAGE_LABELS.get(lead.stage, lead.stage),
            "reason": reason,
            "urgency": urgency,
        }

    def _get_rule_based_action(self, stage: str, follow_ups: list) -> str:
        """基于规则推荐行动"""
        actions = {
            "new": "尽快首次联系，了解客户基本需求",
            "contacted": "发送产品介绍资料，安排演示",
            "interested": "准备报价方案，推进商务谈判",
            "quoted": "跟进报价反馈，解答疑问",
        }
        return actions.get(stage, "保持定期跟进")

    async def _get_llm_action(self, company, stage: str, follow_ups: list) -> str | None:
        """使用 LLM 推荐行动"""
        try:
            fu_summary = "; ".join(f"[{fu.follow_type}]{fu.content[:50]}" for fu in follow_ups[:3]) if follow_ups else "无"
            messages = [
                LLMMessage(role="system", content="你是 B2B 销售跟进策略顾问。用一句话推荐下一步行动。"),
                LLMMessage(role="user", content=(
                    f"企业：{company.name}，行业：{company.industry or '未知'}，"
                    f"阶段：{LEAD_STAGE_LABELS.get(stage, stage)}，"
                    f"最近跟进：{fu_summary}。推荐下一步行动？"
                )),
            ]
            resp = await router.chat(messages, temperature=0.5, max_tokens=200)
            if resp.success:
                return resp.content.strip()
            return None
        except Exception as e:
            logger.debug(f"LLM 行动推荐失败: {e}")
            return None

    def _calculate_schedule(self, stage: str) -> tuple[datetime, str]:
        """根据阶段计算建议跟进时间"""
        now = utcnow()
        schedules = {
            "new": (now + timedelta(hours=4), "新线索4小时内首次联系"),
            "contacted": (now + timedelta(days=2), "已联系2天后跟进"),
            "interested": (now + timedelta(days=3), "有意向3天内报价"),
            "quoted": (now + timedelta(days=1), "已报价1天后确认"),
        }
        return schedules.get(stage, (now + timedelta(days=3), "3天内跟进"))


follow_up_advisor_service = FollowUpAdvisorService()
