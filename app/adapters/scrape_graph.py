"""
ScrapeGraphAI 智能提取适配器
使用 AI 从任意网页提取企业信息
支持本地 LLM（Ollama）完全免费运行
"""

import json
from typing import Optional
from loguru import logger
from app.adapters.base import BaseSource, CompanyResult


class ScrapeGraphAdapter(BaseSource):
    """
    ScrapeGraphAI 智能提取适配器

    使用自然语言描述从任意网页提取企业信息
    支持 DeepSeek/OpenAI 等 API Key 调用
    """

    name = "scrape_graph"

    def __init__(self):
        from app.config import settings
        self.llm_model = settings.SCRAPEGRAPH_MODEL
        self.api_key = settings.SCRAPEGRAPH_API_KEY
        self.base_url = settings.SCRAPEGRAPH_API_BASE
        self._available = None

    def _get_config(self) -> dict:
        """获取 ScrapeGraphAI 配置"""
        config = {
            "llm": {
                "model": self.llm_model,
            },
            "verbose": False,
            "headless": True,
        }

        if self.api_key:
            config["llm"]["api_key"] = self.api_key
        if self.base_url:
            config["llm"]["base_url"] = self.base_url

        return config

    async def is_available(self) -> bool:
        """检查 ScrapeGraphAI 是否可用（需要 API Key）"""
        if self._available is not None:
            return self._available

        if not self.api_key:
            self._available = False
            logger.debug("[ScrapeGraphAI] 未配置 API Key，跳过")
            return False

        try:
            from scrapegraphai.graphs import SmartScraperGraph
            self._available = True
            logger.info(f"[ScrapeGraphAI] 可用，模型: {self.llm_model}")
        except Exception as e:
            self._available = False
            logger.warning(f"[ScrapeGraphAI] 不可用: {e}")

        return self._available

    async def search(
        self,
        keywords: list[str],
        location: Optional[str] = None,
        industry: Optional[str] = None,
        limit: int = 20,
    ) -> list[CompanyResult]:
        """
        ScrapeGraphAI 不直接搜索，而是从给定的 URL 提取信息
        这个方法返回空列表，需要配合搜索引擎使用
        """
        logger.info("[ScrapeGraphAI] 此适配器用于从 URL 提取信息，请使用 extract_from_url 方法")
        return []

    async def extract_from_url(self, url: str) -> Optional[CompanyResult]:
        """
        从指定 URL 智能提取企业信息

        Args:
            url: 企业官网或企业信息页面的 URL

        Returns:
            提取到的企业信息
        """
        if not await self.is_available():
            logger.warning("[ScrapeGraphAI] 不可用，跳过")
            return None

        logger.info(f"[ScrapeGraphAI] 从 URL 提取: {url}")

        try:
            from scrapegraphai.graphs import SmartScraperGraph

            prompt = """
            从这个页面提取企业的所有信息，包括：
            - 公司名称
            - 统一社会信用代码
            - 法定代表人
            - 注册资本
            - 成立日期
            - 经营状态
            - 所属行业
            - 注册地址/办公地址
            - 联系电话（手机和座机）
            - 电子邮箱
            - 官方网站
            - 经营范围
            - 公司简介

            请以 JSON 格式返回，字段名使用中文。
            如果某个信息找不到，对应字段返回空字符串。
            """

            graph = SmartScraperGraph(
                prompt=prompt,
                source=url,
                config=self._get_config(),
            )

            result = graph.run()

            if not result:
                return None

            # 解析结果
            return self._parse_result(result, url)

        except Exception as e:
            logger.error(f"[ScrapeGraphAI] 提取失败: {e}")
            return None

    async def enrich_company(self, company: CompanyResult) -> CompanyResult:
        """
        丰富企业信息（从企业官网提取更多数据）

        Args:
            company: 已有的企业信息

        Returns:
            丰富后的企业信息
        """
        if not company.source_url or not company.source_url.startswith("http"):
            return company

        enriched = await self.extract_from_url(company.source_url)
        if not enriched:
            return company

        # 合并信息（保留原有数据，补充新数据）
        return self._merge_results(company, enriched)

    def _parse_result(self, result: dict, url: str) -> Optional[CompanyResult]:
        """解析 ScrapeGraphAI 返回的结果"""
        # ScrapeGraphAI 可能返回嵌套的字典
        data = result
        if isinstance(result, dict):
            # 尝试找到实际数据
            for key in ["content", "data", "result", "company"]:
                if key in result and isinstance(result[key], dict):
                    data = result[key]
                    break

        # 提取字段（支持中英文字段名）
        name = (
            data.get("公司名称", "") or data.get("company_name", "") or
            data.get("company", "") or data.get("name", "")
        )

        if not name:
            return None

        return CompanyResult(
            name=str(name).strip(),
            unified_credit_code=str(data.get("统一社会信用代码", "") or data.get("credit_code", "")).strip(),
            legal_person=str(data.get("法定代表人", "") or data.get("legal_person", "")).strip(),
            registered_capital=str(data.get("注册资本", "") or data.get("registered_capital", "")).strip(),
            establishment_date=str(data.get("成立日期", "") or data.get("establishment_date", "")).strip(),
            status=str(data.get("经营状态", "") or data.get("status", "")).strip(),
            industry=str(data.get("所属行业", "") or data.get("industry", "")).strip(),
            address=str(data.get("注册地址", "") or data.get("办公地址", "") or data.get("address", "")).strip(),
            phone=str(data.get("联系电话", "") or data.get("电话", "") or data.get("phone", "")).strip(),
            email=str(data.get("电子邮箱", "") or data.get("邮箱", "") or data.get("email", "")).strip(),
            website=str(data.get("官方网站", "") or data.get("网站", "") or data.get("website", "")).strip(),
            business_scope=str(data.get("经营范围", "") or data.get("business_scope", "")).strip(),
            description=str(data.get("公司简介", "") or data.get("description", "")).strip()[:500],
            source_platform="scrape_graph",
            source_url=url,
            raw_data=data,
        )

    def _merge_results(self, original: CompanyResult, new: CompanyResult) -> CompanyResult:
        """合并两个企业结果（保留原有数据，补充新数据）"""
        # 创建原始数据的副本
        merged_fields = {}

        for field in ["unified_credit_code", "industry", "address", "legal_person",
                       "registered_capital", "status", "establishment_date",
                       "business_scope", "phone", "email", "website", "description"]:
            original_val = getattr(original, field, "")
            new_val = getattr(new, field, "")
            # 如果原来没有，用新的
            merged_fields[field] = original_val if original_val else new_val

        return CompanyResult(
            name=original.name,
            source_platform=original.source_platform,
            source_url=original.source_url,
            raw_data=original.raw_data,
            **merged_fields,
        )

    async def get_detail(self, company_id_or_url: str) -> Optional[CompanyResult]:
        """获取企业详情"""
        if company_id_or_url.startswith("http"):
            return await self.extract_from_url(company_id_or_url)
        return None

    async def close(self):
        pass
