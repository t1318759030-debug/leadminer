"""
6级验证系统
验证联系方式的真实性，生成 0-100 的可信度评分
"""

from __future__ import annotations

import time

from loguru import logger
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.contact import Contact
from app.models.verification import Verification
from app.services.verification_strategies import (
    verify_format,
    verify_business,
    verify_cross_platform,
    verify_domain,
    verify_phone_format,
    verify_business_scope,
    verify_website_async,
)


class _VerificationCache:
    """
    验证结果缓存（dict + TTL）
    避免短时间内对同一联系人重复验证
    """

    def __init__(self, default_ttl: int = 600):
        self._store: dict[str, tuple[float, dict]] = {}
        self._default_ttl = default_ttl

    def get(self, key: str) -> dict | None:
        if key not in self._store:
            return None
        expires_at, value = self._store[key]
        if time.monotonic() > expires_at:
            del self._store[key]
            return None
        return value

    def set(self, key: str, value: dict, ttl: int | None = None) -> None:
        expires_at = time.monotonic() + (ttl or self._default_ttl)
        self._store[key] = (expires_at, value)

    def invalidate(self, key: str) -> None:
        self._store.pop(key, None)

    def clear(self) -> None:
        self._store.clear()


class VerificationService:
    """
    6级验证系统

    级别 | 验证内容          | 权重
    -----|-----------------|------
    L1   | 格式验证          | 10分
    L2   | 工商交叉验证       | 25分
    L3   | 多平台交叉验证     | 20分
    L4   | 域名匹配          | 15分
    L5   | 号码检测          | 20分
    L6   | 人工确认          | 10分
    """

    LEVEL_WEIGHTS = {
        1: 10,
        2: 25,
        3: 20,
        4: 15,
        5: 20,
        6: 10,
        7: 5,
        8: 5,
    }

    def __init__(self):
        self._cache = _VerificationCache(default_ttl=600)

    async def verify_contact(self, contact_id: int, db: Session | None = None) -> dict:
        """
        对联系人进行完整验证

        Args:
            contact_id: 联系人ID
            db: 可选的数据库会话（依赖注入），None 时自动创建

        Returns:
            验证结果，包含总分和各级别详情
        """
        cache_key = f"verify:{contact_id}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.debug(f"命中验证缓存: contact_id={contact_id}")
            return cached

        own_session = db is None
        db = db or SessionLocal()

        try:
            contact = db.query(Contact).filter(Contact.id == contact_id).first()
            if not contact:
                return {"success": False, "message": "联系人不存在"}

            from app.models.company import Company, DataSource

            company = db.query(Company).filter(Company.id == contact.company_id).first()
            data_sources = db.query(DataSource).filter(
                DataSource.company_id == contact.company_id
            ).all()

            results = {}
            total_score = 0

            l1_result = self._verify_format(contact)
            results["L1_格式验证"] = l1_result
            if l1_result["pass"]:
                total_score += self.LEVEL_WEIGHTS[1]

            l2_result = self._verify_business(company)
            results["L2_工商交叉验证"] = l2_result
            if l2_result["pass"]:
                total_score += self.LEVEL_WEIGHTS[2]

            l3_result = self._verify_cross_platform(data_sources)
            results["L3_多平台交叉验证"] = l3_result
            if l3_result["pass"]:
                total_score += self.LEVEL_WEIGHTS[3]

            l4_result = self._verify_domain(contact, company)
            results["L4_域名匹配"] = l4_result
            if l4_result["pass"]:
                total_score += self.LEVEL_WEIGHTS[4]

            l5_result = self._verify_phone_format(contact)
            results["L5_号码检测"] = l5_result
            if l5_result["pass"]:
                total_score += self.LEVEL_WEIGHTS[5]

            l6_result = {"pass": False, "detail": "等待人工确认"}
            results["L6_人工确认"] = l6_result

            l7_result = self._verify_business_scope(company)
            results["L7_经营范围"] = l7_result
            if l7_result["pass"]:
                total_score += self.LEVEL_WEIGHTS[7]

            l8_result = await self._verify_website_async(company)
            results["L8_官网验证"] = l8_result
            if l8_result["pass"]:
                total_score += self.LEVEL_WEIGHTS[8]

            contact.verification_score = total_score
            db.commit()

            for level, result in results.items():
                level_num = int(level[1])
                verification = Verification(
                    contact_id=contact_id,
                    level=level_num,
                    method=level.split("_")[1],
                    result="pass" if result["pass"] else "fail",
                    score=self.LEVEL_WEIGHTS[level_num] if result["pass"] else 0,
                    detail=result.get("detail", ""),
                )
                db.add(verification)
            db.commit()

            response = {
                "success": True,
                "total_score": total_score,
                "max_score": sum(self.LEVEL_WEIGHTS.values()),
                "details": results,
            }

            self._cache.set(cache_key, response)
            return response

        finally:
            if own_session:
                db.close()

    def _verify_format(self, contact: Contact) -> dict:
        """L1: 格式验证（委托给 strategies 模块）"""
        return verify_format(contact)

    def _verify_business(self, company) -> dict:
        """L2: 工商交叉验证（委托给 strategies 模块）"""
        return verify_business(company)

    def _verify_cross_platform(self, data_sources: list) -> dict:
        """L3: 多平台交叉验证（委托给 strategies 模块）"""
        return verify_cross_platform(data_sources)

    def _verify_domain(self, contact: Contact, company) -> dict:
        """L4: 域名匹配（委托给 strategies 模块）"""
        return verify_domain(contact, company)

    def _verify_phone_format(self, contact: Contact) -> dict:
        """L5: 号码格式检测（委托给 strategies 模块）"""
        return verify_phone_format(contact)

    def _verify_business_scope(self, company) -> dict:
        """L7: 经营范围匹配度（委托给 strategies 模块）"""
        return verify_business_scope(company)

    async def _verify_website_async(self, company) -> dict:
        """L8: 官网验证（委托给 strategies 模块）"""
        return await verify_website_async(company)

    async def manual_verify(
        self,
        contact_id: int,
        verified: bool,
        note: str = "",
        db: Session | None = None,
    ) -> dict:
        """
        L6: 人工确认

        Args:
            contact_id: 联系人ID
            verified: 是否验证通过
            note: 人工备注
            db: 可选的数据库会话（依赖注入），None 时自动创建

        Returns:
            操作结果
        """
        own_session = db is None
        db = db or SessionLocal()

        try:
            contact = db.query(Contact).filter(Contact.id == contact_id).first()
            if not contact:
                return {"success": False, "message": "联系人不存在"}

            if verified:
                contact.verification_score = min(100, (contact.verification_score or 0) + self.LEVEL_WEIGHTS[6])
                contact.is_verified = True

            verification = Verification(
                contact_id=contact_id,
                level=6,
                method="人工确认",
                result="pass" if verified else "fail",
                score=self.LEVEL_WEIGHTS[6] if verified else 0,
                detail=note or ("人工确认通过" if verified else "人工确认未通过"),
            )
            db.add(verification)
            db.commit()

            self._cache.invalidate(f"verify:{contact_id}")

            return {
                "success": True,
                "message": "已更新人工确认状态",
                "new_score": contact.verification_score,
            }
        finally:
            if own_session:
                db.close()


# 全局验证服务实例
verification_service = VerificationService()
