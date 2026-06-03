"""
触达话术生成服务
基于企业信息和联系人，使用 LLM 生成个性化触达话术
支持痛点提取、效果追踪、多步触达序列、行业定制
"""

from loguru import logger

from app.database import SessionLocal
from app.models.company import Company
from app.models.contact import Contact
from app.models.outreach import OutreachDraft, OUTREACH_STATUS_LABELS
from app.services.common.scope_analyzer import extract_pain_points
from app.services.outreach_constants import SEQUENCE_CONFIGS
from app.services.outreach_prompt_builder import (
    build_email_prompt, build_call_prompt, build_wechat_prompt,
)
from app.llm.providers import LLMMessage, router


class OutreachGeneratorService:
    """触达话术生成服务"""

    async def generate_email(self, company_id: int, product_desc: str, tone: str = "professional") -> dict:
        """生成个性化邮件触达话术

        Args:
            company_id: 企业 ID
            product_desc: 产品描述
            tone: 语气风格 professional/friendly/formal

        Returns:
            dict: 包含 success/content/type/draft_id 或 success=False/message
        """
        db = SessionLocal()
        try:
            company, contact = self._get_company_and_contact(db, company_id)
            if not company:
                return {"success": False, "message": "企业不存在"}

            pain_points = self._extract_pain_points(company)
            prompt = build_email_prompt(company, contact, product_desc, tone, pain_points)
            content = await self._call_llm(prompt)
            if content is None:
                return {"success": False, "message": "话术生成失败，请稍后重试"}

            draft = self._save_draft(db, company_id, "email", content, product_desc, tone)
            return {"success": True, "content": content, "type": "email", "draft_id": draft.id}
        except Exception as e:
            logger.error(f"生成邮件话术失败: {e}")
            return {"success": False, "message": f"生成失败: {e}"}
        finally:
            db.close()

    async def generate_call_script(self, company_id: int, product_desc: str) -> dict:
        """生成电话话术

        Args:
            company_id: 企业 ID
            product_desc: 产品描述

        Returns:
            dict: 包含 success/content/type/draft_id
        """
        db = SessionLocal()
        try:
            company, contact = self._get_company_and_contact(db, company_id)
            if not company:
                return {"success": False, "message": "企业不存在"}

            pain_points = self._extract_pain_points(company)
            prompt = build_call_prompt(company, contact, product_desc, pain_points)
            content = await self._call_llm(prompt)
            if content is None:
                return {"success": False, "message": "话术生成失败，请稍后重试"}

            draft = self._save_draft(db, company_id, "call", content, product_desc, "professional")
            return {"success": True, "content": content, "type": "call", "draft_id": draft.id}
        except Exception as e:
            logger.error(f"生成电话话术失败: {e}")
            return {"success": False, "message": f"生成失败: {e}"}
        finally:
            db.close()

    async def generate_wechat_message(self, company_id: int, product_desc: str) -> dict:
        """生成微信消息

        Args:
            company_id: 企业 ID
            product_desc: 产品描述

        Returns:
            dict: 包含 success/content/type/draft_id
        """
        db = SessionLocal()
        try:
            company, contact = self._get_company_and_contact(db, company_id)
            if not company:
                return {"success": False, "message": "企业不存在"}

            pain_points = self._extract_pain_points(company)
            prompt = build_wechat_prompt(company, contact, product_desc, pain_points)
            content = await self._call_llm(prompt)
            if content is None:
                return {"success": False, "message": "话术生成失败，请稍后重试"}

            draft = self._save_draft(db, company_id, "wechat", content, product_desc, "friendly")
            return {"success": True, "content": content, "type": "wechat", "draft_id": draft.id}
        except Exception as e:
            logger.error(f"生成微信消息失败: {e}")
            return {"success": False, "message": f"生成失败: {e}"}
        finally:
            db.close()

    async def generate_outreach_sequence(
        self, company_id: int, product_desc: str, sequence_type: str = "standard"
    ) -> dict:
        """生成多步触达序列

        Args:
            company_id: 企业 ID
            product_desc: 产品描述
            sequence_type: 序列类型 standard/aggressive/gentle

        Returns:
            dict: 包含 success/sequence/steps 或 success=False/message
        """
        valid_types = list(SEQUENCE_CONFIGS.keys())
        if sequence_type not in valid_types:
            return {"success": False, "message": f"无效序列类型，可选: {', '.join(valid_types)}"}

        db = SessionLocal()
        try:
            company, contact = self._get_company_and_contact(db, company_id)
            if not company:
                return {"success": False, "message": "企业不存在"}

            pain_points = self._extract_pain_points(company)
            config = SEQUENCE_CONFIGS[sequence_type]
            steps = []
            saved_drafts = []

            for step_cfg in config:
                prompt = self._build_step_prompt(company, contact, product_desc, step_cfg, pain_points)
                content = await self._call_llm(prompt)
                if content is None:
                    self._rollback_drafts(db, saved_drafts)
                    return {"success": False, "message": f"第{step_cfg['step']}步话术生成失败"}

                draft = self._save_draft(db, company_id, step_cfg["type"], content, product_desc, "professional")
                saved_drafts.append(draft.id)
                steps.append({
                    "step": step_cfg["step"],
                    "type": step_cfg["type"],
                    "label": step_cfg["label"],
                    "delay_days": step_cfg["delay_days"],
                    "content": content,
                    "draft_id": draft.id,
                })

            return {"success": True, "sequence_type": sequence_type, "steps": steps}
        except Exception as e:
            logger.error(f"生成触达序列失败: {e}")
            return {"success": False, "message": f"生成失败: {e}"}
        finally:
            db.close()

    async def get_history(self, company_id: int) -> list[dict]:
        """获取历史草稿

        Args:
            company_id: 企业 ID

        Returns:
            list[dict]: 历史草稿列表
        """
        db = SessionLocal()
        try:
            drafts = db.query(OutreachDraft).filter(
                OutreachDraft.company_id == company_id
            ).order_by(OutreachDraft.created_at.desc()).all()
            return [self._draft_to_dict(d) for d in drafts]
        finally:
            db.close()

    def _extract_pain_points(self, company: Company) -> list[str]:
        """从企业信息提取痛点

        Args:
            company: 企业对象

        Returns:
            list[str]: 痛点列表
        """
        try:
            return extract_pain_points(
                business_scope=company.business_scope or "",
                industry=company.industry or "",
            )
        except Exception as e:
            logger.warning(f"痛点提取失败，使用空列表: {e}")
            return []

    def _build_step_prompt(self, company, contact, product_desc: str, step_cfg: dict, pain_points: list[str]) -> str:
        """构建序列步骤的提示词

        Args:
            company: 企业对象
            contact: 联系人对象
            product_desc: 产品描述
            step_cfg: 步骤配置
            pain_points: 痛点列表

        Returns:
            str: 提示词
        """
        builders = {
            "email": lambda: build_email_prompt(company, contact, product_desc, "professional", pain_points),
            "call": lambda: build_call_prompt(company, contact, product_desc, pain_points),
            "wechat": lambda: build_wechat_prompt(company, contact, product_desc, pain_points),
        }
        builder = builders.get(step_cfg["type"])
        if builder is None:
            return build_email_prompt(company, contact, product_desc, "professional", pain_points)
        return builder()

    def _rollback_drafts(self, db, draft_ids: list[int]) -> None:
        """回滚已保存的草稿

        Args:
            db: 数据库会话
            draft_ids: 需要删除的草稿 ID 列表
        """
        if not draft_ids:
            return
        try:
            db.query(OutreachDraft).filter(OutreachDraft.id.in_(draft_ids)).delete(synchronize_session="fetch")
            db.commit()
            logger.info(f"已回滚 {len(draft_ids)} 条草稿")
        except Exception as e:
            logger.error(f"回滚草稿失败: {e}")
            db.rollback()

    def _get_company_and_contact(self, db, company_id: int) -> tuple:
        """获取企业信息和主要联系人

        Args:
            db: 数据库会话
            company_id: 企业 ID

        Returns:
            tuple: (Company, Contact|None)
        """
        company = db.query(Company).filter(Company.id == company_id).first()
        if not company:
            return None, None
        contact = db.query(Contact).filter(
            Contact.company_id == company_id, Contact.is_primary == True
        ).first()
        if not contact:
            contact = db.query(Contact).filter(Contact.company_id == company_id).first()
        return company, contact

    async def _call_llm(self, prompt: str) -> str | None:
        """调用 LLM 生成内容

        Args:
            prompt: 提示词

        Returns:
            str|None: 生成内容，失败返回 None
        """
        try:
            messages = [
                LLMMessage(role="system", content="你是一个专业的 B2B 销售话术撰写助手。"),
                LLMMessage(role="user", content=prompt),
            ]
            resp = await router.chat(messages, temperature=0.7, max_tokens=1000)
            if not resp.success:
                logger.warning(f"LLM 话术生成失败: {resp.error}")
                return None
            return resp.content.strip()
        except Exception as e:
            logger.error(f"LLM 调用异常: {e}")
            return None

    def _save_draft(self, db, company_id: int, outreach_type: str,
                    content: str, product_desc: str, tone: str) -> OutreachDraft:
        """保存草稿到数据库"""
        draft = OutreachDraft(
            company_id=company_id, type=outreach_type,
            content=content, product_desc=product_desc, tone=tone,
        )
        db.add(draft)
        db.commit()
        return draft

    def _draft_to_dict(self, draft: OutreachDraft) -> dict:
        """将草稿对象转为字典"""
        return {
            "id": draft.id,
            "company_id": draft.company_id,
            "type": draft.type,
            "type_label": {"email": "邮件", "call": "电话", "wechat": "微信", "followup": "跟进"}.get(draft.type, draft.type),
            "content": draft.content,
            "product_desc": draft.product_desc,
            "tone": draft.tone,
            "status": draft.status,
            "status_label": OUTREACH_STATUS_LABELS.get(draft.status, draft.status),
            "effectiveness_score": draft.effectiveness_score,
            "sent_at": draft.sent_at.strftime("%Y-%m-%d %H:%M") if draft.sent_at else None,
            "replied_at": draft.replied_at.strftime("%Y-%m-%d %H:%M") if draft.replied_at else None,
            "created_at": draft.created_at.strftime("%Y-%m-%d %H:%M") if draft.created_at else None,
        }


outreach_generator_service = OutreachGeneratorService()
