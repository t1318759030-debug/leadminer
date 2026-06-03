"""
统一搜索服务
支持多关键词、多平台并发搜索、去重合并、结果保存
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import time
from dataclasses import asdict
from typing import Optional

from loguru import logger
from fuzzywuzzy import fuzz

import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.adapters.base import CompanyResult
from app.adapters.registry import registry
from app.models.company import Company


class _SimpleCache:
    """
    简易内存缓存（dict + TTL）
    不引入外部依赖，适合短期缓存搜索结果
    """

    def __init__(self, default_ttl: int = 300):
        self._store: dict[str, tuple[float, object]] = {}
        self._default_ttl = default_ttl

    def get(self, key: str) -> object | None:
        if key not in self._store:
            return None
        expires_at, value = self._store[key]
        if time.monotonic() > expires_at:
            del self._store[key]
            return None
        return value

    def set(self, key: str, value: object, ttl: int | None = None) -> None:
        expires_at = time.monotonic() + (ttl or self._default_ttl)
        self._store[key] = (expires_at, value)

    def clear(self) -> None:
        self._store.clear()


class SearchService:
    """
    统一搜索服务

    功能：
    1. 多关键词解析
    2. 多平台并发搜索
    3. 结果去重（精确匹配 + 模糊匹配）
    4. 结果合并排序
    5. 内存缓存
    """

    def __init__(self):
        self.duplicate_threshold = 85
        self._cache = _SimpleCache(default_ttl=300)

    @classmethod
    def create(cls, **kwargs) -> SearchService:
        """
        工厂方法，支持依赖注入

        用法：
            service = SearchService.create()
            service = SearchService.create(duplicate_threshold=90)
        """
        instance = cls()
        for key, value in kwargs.items():
            if hasattr(instance, key):
                setattr(instance, key, value)
        return instance

    async def search(
        self,
        keywords: list[str],
        location: Optional[str] = None,
        industry: Optional[str] = None,
        platforms: Optional[list[str]] = None,
        limit: int = 20,
    ) -> list[CompanyResult]:
        """
        统一搜索入口

        Args:
            keywords: 关键词列表（如 ["软件开发", "人工智能"]）
            location: 地区筛选（如 "上海"）
            industry: 行业筛选（如 "科技"）
            platforms: 指定平台列表，None 表示所有可用平台
            limit: 每个平台的最大返回数

        Returns:
            去重合并后的企业列表
        """
        cache_key = self._build_cache_key(keywords, location, industry, platforms, limit)
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.info(f"命中搜索缓存: {cache_key[:32]}...")
            return cached

        logger.info(f"开始搜索: keywords={keywords}, location={location}, industry={industry}")

        adapters = registry.get_available()
        if platforms:
            adapters = [a for a in adapters if a.name in platforms]

        if not adapters:
            logger.warning("没有可用的平台适配器")
            return []

        logger.info(f"使用 {len(adapters)} 个平台: {[a.name for a in adapters]}")

        tasks = [
            self._safe_search(adapter, keywords, location, industry, limit)
            for adapter in adapters
        ]
        results_per_platform = await asyncio.gather(*tasks, return_exceptions=True)

        all_results = []
        for adapter, results in zip(adapters, results_per_platform):
            if isinstance(results, Exception):
                logger.error(f"平台 {adapter.name} 搜索失败: {results}")
                continue
            all_results.extend(results)

        logger.info(f"共获取 {len(all_results)} 条原始结果")

        deduplicated = self._deduplicate(all_results)
        logger.info(f"去重后 {len(deduplicated)} 条结果")

        self._cache.set(cache_key, deduplicated)
        return deduplicated

    async def _safe_search(
        self,
        adapter,
        keywords: list[str],
        location: Optional[str],
        industry: Optional[str],
        limit: int,
    ) -> list[CompanyResult]:
        """安全搜索（捕获异常）"""
        try:
            return await adapter.search(keywords, location, industry, limit)
        except Exception as e:
            logger.error(f"[{adapter.name}] 搜索失败: {e}")
            return []

    def _deduplicate(self, results: list[CompanyResult]) -> list[CompanyResult]:
        """
        去重逻辑（两阶段优化）：
        1. 精确匹配：统一社会信用代码 + 名称哈希，O(1) 查找
        2. 模糊匹配：仅对未精确匹配的记录做 O(n) 模糊比对
        3. 合并策略：保留最完整的记录
        """
        unique: dict[str, CompanyResult] = {}
        need_fuzzy: list[CompanyResult] = []

        for company in results:
            if company.unified_credit_code:
                key = f"credit:{company.unified_credit_code}"
                if key in unique:
                    unique[key] = self._merge(unique[key], company)
                else:
                    unique[key] = company
                continue

            name_hash = hashlib.md5(company.name.encode("utf-8")).hexdigest()
            name_key = f"name:{name_hash}"
            if name_key in unique:
                unique[name_key] = self._merge(unique[name_key], company)
                continue

            need_fuzzy.append(company)

        for company in need_fuzzy:
            matched_key = None
            for key, existing in unique.items():
                if not key.startswith("name:"):
                    continue
                similarity = fuzz.ratio(company.name, existing.name)
                if similarity >= self.duplicate_threshold:
                    matched_key = key
                    break

            if matched_key:
                unique[matched_key] = self._merge(unique[matched_key], company)
            else:
                name_hash = hashlib.md5(company.name.encode("utf-8")).hexdigest()
                unique[f"name:{name_hash}"] = company

        return list(unique.values())

    async def search_and_save(
        self,
        keywords: list[str],
        location: Optional[str] = None,
        industry: Optional[str] = None,
        platforms: Optional[list[str]] = None,
        limit: int = 20,
    ) -> list[CompanyResult]:
        """搜索并保存结果到数据库（含网站丰富）"""
        results = await self.search(keywords, location, industry, platforms, limit)

        if results:
            results = await self._enrich_from_websites(results)
            saved_count = await self.save_to_db(results, keywords, location, industry)
            logger.info(f"搜索完成，保存 {saved_count} 条企业到数据库")

        return results

    async def _enrich_from_websites(self, results: list[CompanyResult]) -> list[CompanyResult]:
        """
        从企业网站丰富信息
        只对有官网但缺少电话/邮箱的企业进行补充
        """
        need_enrich = [r for r in results if r.source_url and r.source_url.startswith("http") and (not r.phone or not r.email)]
        if not need_enrich:
            return results

        need_enrich = need_enrich[:10]
        logger.info(f"正在丰富 {len(need_enrich)} 家企业网站信息...")

        semaphore = asyncio.Semaphore(3)

        async def enrich_one(company: CompanyResult) -> CompanyResult:
            async with semaphore:
                try:
                    return await self._extract_from_website(company)
                except Exception as e:
                    logger.debug(f"丰富 {company.name} 失败: {e}")
                    return company

        enriched = await asyncio.gather(*[enrich_one(c) for c in need_enrich])

        enriched_map = {c.name: c for c in enriched}
        return [enriched_map.get(r.name, r) for r in results]

    async def _extract_from_website(self, company: CompanyResult) -> CompanyResult:
        """
        从网站提取电话、邮箱、地址
        优先使用注册表中的共享 httpx 客户端，避免重复创建连接
        """
        from app.middleware import is_private_url

        url = company.source_url
        if not url:
            return company

        if is_private_url(url):
            logger.debug(f"SSRF 防护: 跳过私有地址 {url}")
            return company

        client = registry.get_shared_client()
        use_shared = client is not None and not getattr(client, "is_closed", True)

        try:
            if use_shared:
                resp = await client.get(url, headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                })
            else:
                async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as fallback:
                    resp = await fallback.get(url, headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                    })

            resp.raise_for_status()
            page_text = BeautifulSoup(resp.text, "lxml").get_text(" ", strip=True)

            if not company.phone:
                m = re.search(r'1[3-9]\d{9}', page_text)
                if m:
                    company.phone = m.group()
                else:
                    m = re.search(r'0\d{2,3}[-\s]?\d{7,8}', page_text)
                    if m:
                        company.phone = m.group()

            if not company.email:
                m = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', page_text)
                if m:
                    company.email = m.group()

            if not company.address:
                m = re.search(r'([一-龥]{2,}(?:省|市|区|县)[一-龥\d]*?(?:路|街|号|栋|层|室)[一-龥\d]*)', page_text)
                if m:
                    company.address = m.group(1)

        except Exception as e:
            logger.debug(f"访问 {url} 失败: {e}")

        return company

    async def save_to_db(
        self,
        results: list[CompanyResult],
        keywords: list[str] | None = None,
        location: str | None = None,
        industry: str | None = None,
        db: Session | None = None,
    ) -> int:
        """
        保存搜索结果到数据库

        批量事务策略：一个 session 处理所有记录，失败时逐条回退。
        如果传入 db session，由调用方管理生命周期；否则自动创建。

        Args:
            results: 搜索结果列表
            keywords: 搜索关键词（用于记录搜索历史）
            location: 地区筛选
            industry: 行业筛选
            db: 可选的数据库会话（依赖注入）

        Returns:
            成功保存的记录数
        """
        from app.database import SessionLocal
        from app.models.company import Company, DataSource
        from app.models.search_history import SearchHistory

        own_session = db is None
        db = db or SessionLocal()
        saved_count = 0

        try:
            if keywords:
                try:
                    history = SearchHistory(
                        keywords=keywords,
                        filters={"location": location, "industry": industry},
                        platforms=list(set(r.source_platform for r in results if r.source_platform)),
                        result_count=len(results),
                    )
                    db.add(history)
                    db.commit()
                except Exception as e:
                    db.rollback()
                    logger.warning(f"保存搜索历史失败: {e}")

            for result in results:
                try:
                    existing = None
                    if result.unified_credit_code:
                        existing = db.query(Company).filter(
                            Company.unified_credit_code == result.unified_credit_code
                        ).first()
                    if not existing:
                        existing = db.query(Company).filter(
                            Company.name == result.name
                        ).first()

                    if existing:
                        self._update_company(existing, result)
                        company = existing
                    else:
                        company = Company(
                            name=result.name,
                            unified_credit_code=result.unified_credit_code,
                            industry=result.industry,
                            address=result.address,
                            website=result.website,
                            legal_person=result.legal_person,
                            registered_capital=result.registered_capital,
                            status=result.status,
                            establishment_date=result.establishment_date,
                            business_scope=result.business_scope,
                            description=result.description,
                            source_platform=result.source_platform,
                            source_url=result.source_url,
                            raw_data=result.raw_data,
                        )
                        db.add(company)
                        db.flush()

                    db.add(DataSource(
                        company_id=company.id,
                        platform=result.source_platform,
                        raw_data=result.raw_data,
                    ))

                    if result.phone or result.email:
                        from app.models.contact import Contact
                        exists = db.query(Contact).filter(
                            Contact.company_id == company.id,
                            Contact.phone == result.phone,
                        ).first()
                        if not exists:
                            db.add(Contact(
                                company_id=company.id,
                                phone=result.phone,
                                email=result.email,
                                is_primary=True,
                            ))

                    db.commit()
                    result.db_id = company.id
                    saved_count += 1

                except Exception as e:
                    db.rollback()
                    logger.warning(f"保存企业 {result.name} 失败: {e}")

        finally:
            if own_session:
                db.close()

        return saved_count

    def _update_company(self, company: Company, result: CompanyResult):
        """更新已有企业的信息（只填充空字段）"""
        fields = [
            "industry", "address", "website", "legal_person",
            "registered_capital", "status", "establishment_date",
            "business_scope", "description", "source_platform",
        ]
        for field in fields:
            existing_val = getattr(company, field)
            new_val = getattr(result, field)
            if not existing_val and new_val:
                setattr(company, field, new_val)

    def _merge(self, existing: CompanyResult, new: CompanyResult) -> CompanyResult:
        """合并两个企业记录，保留最完整的信息（返回新对象，不修改原始数据）"""
        merged = CompanyResult(**asdict(existing))
        for field in [
            "unified_credit_code", "industry", "province", "city", "address",
            "website", "legal_person", "registered_capital", "status",
            "establishment_date", "business_scope", "description",
            "employee_count", "phone", "email",
        ]:
            existing_val = getattr(merged, field)
            new_val = getattr(new, field)
            if not existing_val and new_val:
                setattr(merged, field, new_val)

        if new.source_platform and new.source_platform not in str(merged.source_platform):
            merged.source_platform = f"{merged.source_platform},{new.source_platform}"

        return merged

    @staticmethod
    def _build_cache_key(
        keywords: list[str],
        location: str | None,
        industry: str | None,
        platforms: list[str] | None,
        limit: int,
    ) -> str:
        """构建缓存键"""
        raw = f"{sorted(keywords)}|{location}|{industry}|{sorted(platforms or [])}|{limit}"
        return hashlib.md5(raw.encode("utf-8")).hexdigest()


# 全局搜索服务实例
search_service = SearchService()
