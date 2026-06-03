"""
行业洞察服务
统计行业企业数据、提取关键词、计算增长趋势、调用 LLM 生成分析
"""

import re
from collections import Counter
from typing import Optional
from datetime import datetime

from loguru import logger
from sqlalchemy import func, cast, String

from app.database import SessionLocal
from app.models.company import Company
from app.models.industry_report import IndustryReport
from app.llm.providers import LLMMessage, router as llm_router
from app.llm.prompt_engine import prompt_engine

CURRENCY_RATES = {
    "美元": 7.0,
    "欧元": 7.8,
    "港币": 0.9,
    "日元": 0.05,
}

STOP_WORDS = frozenset({
    "的", "和", "与", "及", "或", "等", "中", "在", "对", "为",
    "以", "于", "从", "到", "由", "被", "把", "让", "向", "往",
    "是", "有", "将", "会", "能", "可", "需", "应", "须", "得",
    "其", "该", "此", "本", "各", "某", "每", "任", "所", "之",
})


class IndustryInsightService:
    """行业洞察服务"""

    async def generate_report(
        self, industry: str, location: Optional[str] = None
    ) -> dict:
        """生成行业洞察报告

        Args:
            industry: 行业名称
            location: 地区（可选）

        Returns:
            包含行业统计、关键词、趋势、AI 分析的字典
        """
        logger.info(f"开始生成行业报告: industry={industry}, location={location}")

        db = SessionLocal()
        try:
            company_count, avg_capital, top_companies = (
                self._query_company_stats(db, industry, location)
            )

            if company_count == 0:
                return self._empty_report(industry, location)

            hot_keywords = await self.get_hot_keywords(industry, location, top_k=20)
            growth_trend = await self.get_growth_trend(industry, months=12)

            analysis, recommendations = await self._generate_ai_analysis(
                industry, location, company_count, avg_capital,
                top_companies, hot_keywords, growth_trend,
            )

            report_data = {
                "industry": industry,
                "location": location or "全国",
                "company_count": company_count,
                "avg_capital": avg_capital,
                "top_companies": top_companies,
                "hot_keywords": hot_keywords,
                "growth_trend": growth_trend,
                "analysis": analysis,
                "recommendations": recommendations,
            }

            self._save_report(db, report_data)
            logger.info(f"行业报告生成完成: {industry}, 企业数={company_count}")
            return report_data

        except Exception as e:
            db.rollback()
            logger.error(f"生成行业报告失败: {e}")
            raise
        finally:
            db.close()

    def _query_company_stats(
        self, db, industry: str, location: Optional[str]
    ) -> tuple[int, str, list[dict]]:
        """查询企业统计数据

        Returns:
            (企业数量, 平均注册资本描述, 头部企业列表)
        """
        query = db.query(Company).filter(Company.industry.contains(industry))
        if location:
            query = query.filter(
                (Company.province.contains(location))
                | (Company.city.contains(location))
            )

        company_count = query.count()

        companies = query.order_by(Company.lead_score.desc()).limit(10).all()

        capitals = [
            self._parse_capital(c.registered_capital)
            for c in companies
            if c.registered_capital
        ]
        valid_capitals = [c for c in capitals if c > 0]
        avg_capital = (
            f"{sum(valid_capitals) / len(valid_capitals):.1f}万人民币"
            if valid_capitals
            else "暂无数据"
        )

        top_companies = [
            {
                "name": c.name,
                "capital": c.registered_capital or "未知",
                "score": c.lead_score or 0,
            }
            for c in companies
        ]

        return company_count, avg_capital, top_companies

    async def get_hot_keywords(
        self,
        industry: str,
        location: Optional[str] = None,
        top_k: int = 20,
    ) -> list[str]:
        """获取行业热门关键词

        Args:
            industry: 行业名称
            location: 地区（可选）
            top_k: 返回前 N 个关键词

        Returns:
            关键词列表
        """
        db = SessionLocal()
        try:
            query = db.query(Company.business_scope).filter(
                Company.industry.contains(industry)
            )
            if location:
                query = query.filter(
                    (Company.province.contains(location))
                    | (Company.city.contains(location))
                )

            scopes = [row[0] for row in query.all() if row[0]]

            keyword_counts = self._extract_keywords_from_scope(scopes)
            return [kw for kw, _ in keyword_counts[:top_k]]

        except Exception as e:
            logger.error(f"获取热门关键词失败: {e}")
            return []
        finally:
            db.close()

    async def get_growth_trend(
        self, industry: str, months: int = 12
    ) -> list[dict]:
        """获取行业增长趋势

        Args:
            industry: 行业名称
            months: 统计月数

        Returns:
            [{month: "YYYY-MM", count: N}, ...] 按月排序
        """
        db = SessionLocal()
        try:
            month_expr = func.substr(Company.establishment_date, 1, 7)

            results = (
                db.query(month_expr.label("month"), func.count().label("count"))
                .filter(Company.industry.contains(industry))
                .filter(Company.establishment_date.isnot(None))
                .filter(Company.establishment_date != "")
                .group_by(month_expr)
                .order_by(month_expr.desc())
                .limit(months)
                .all()
            )

            trend = [
                {"month": row.month, "count": row.count}
                for row in reversed(results)
                if row.month
            ]
            return trend

        except Exception as e:
            logger.error(f"获取增长趋势失败: {e}")
            return []
        finally:
            db.close()

    def _extract_keywords_from_scope(
        self, scopes: list[str]
    ) -> list[tuple[str, int]]:
        """从经营范围列表中提取高频关键词

        优先使用 jieba 分词，不可用时用标点符号切分

        Args:
            scopes: 经营范围文本列表

        Returns:
            [(关键词, 频次), ...] 按频次降序
        """
        try:
            import jieba
            use_jieba = True
        except ImportError:
            use_jieba = False

        counter = Counter()

        for scope in scopes:
            if not scope:
                continue

            if use_jieba:
                words = jieba.cut(scope)
                for w in words:
                    w = w.strip()
                    if len(w) >= 2 and w not in STOP_WORDS:
                        counter[w] += 1
            else:
                parts = re.split(r"[、，,；;。\s]+", scope)
                for p in parts:
                    p = p.strip()
                    if len(p) >= 2 and p not in STOP_WORDS:
                        counter[p] += 1

        return counter.most_common()

    def _parse_capital(self, capital_str: Optional[str]) -> float:
        """解析注册资本字符串为数值（万元）

        Args:
            capital_str: 如 "1000万人民币"、"500万美元"

        Returns:
            万元为单位的数值，解析失败返回 0.0
        """
        if not capital_str:
            return 0.0

        wan_match = re.match(r"([\d.]+)\s*万(.+)", capital_str)
        if wan_match:
            amount = float(wan_match.group(1))
            unit = wan_match.group(2)
            for currency, rate in CURRENCY_RATES.items():
                if currency in unit:
                    return amount * rate
            return amount

        yuan_match = re.match(r"([\d.]+)\s*元(.+)", capital_str)
        if yuan_match:
            amount = float(yuan_match.group(1))
            return amount / 10000.0

        pure_num = re.match(r"([\d.]+)\s*万", capital_str)
        if pure_num:
            return float(pure_num.group(1))

        return 0.0

    async def _generate_ai_analysis(
        self,
        industry: str,
        location: Optional[str],
        company_count: int,
        avg_capital: str,
        top_companies: list[dict],
        hot_keywords: list[str],
        growth_trend: list[dict],
    ) -> tuple[str, str]:
        """调用 LLM 生成行业分析和推荐策略

        Returns:
            (分析文本, 推荐策略)
        """
        try:
            prompt = prompt_engine.render(
                "industry_analysis",
                company_name="行业整体",
                industry=industry,
                scope=f"企业数: {company_count}, 平均注册资本: {avg_capital}, "
                      f"热门关键词: {', '.join(hot_keywords[:10])}",
                tech_stack="",
            )

            messages = [
                LLMMessage(
                    role="system",
                    content="你是一个专业的行业分析顾问，擅长 B2B 市场洞察。",
                ),
                LLMMessage(role="user", content=prompt),
            ]

            response = await llm_router.chat(messages, temperature=0.3)

            if not response.success:
                logger.warning(f"LLM 分析失败: {response.error}")
                return "", ""

            content = response.content

            parts = content.split("推荐策略") if "推荐策略" in content else [content, ""]
            analysis = parts[0].strip()
            recommendations = parts[1].strip() if len(parts) > 1 else ""

            return analysis, recommendations

        except Exception as e:
            logger.error(f"AI 分析生成失败: {e}")
            return "", ""

    def _save_report(self, db, report_data: dict) -> None:
        """保存报告到数据库"""
        report = IndustryReport(
            industry=report_data["industry"],
            location=report_data["location"],
            company_count=report_data["company_count"],
            avg_capital=report_data["avg_capital"],
            top_companies=report_data["top_companies"],
            hot_keywords=report_data["hot_keywords"],
            growth_trend=report_data["growth_trend"],
            analysis=report_data["analysis"],
            recommendations=report_data["recommendations"],
        )
        db.add(report)
        db.commit()

    def _empty_report(self, industry: str, location: Optional[str]) -> dict:
        """返回空报告"""
        return {
            "industry": industry,
            "location": location or "全国",
            "company_count": 0,
            "avg_capital": "暂无数据",
            "top_companies": [],
            "hot_keywords": [],
            "growth_trend": [],
            "analysis": "",
            "recommendations": "",
        }

    async def get_report_list(
        self, industry: Optional[str] = None, limit: int = 20
    ) -> list[dict]:
        """获取历史报告列表

        Args:
            industry: 按行业筛选（可选）
            limit: 返回数量

        Returns:
            报告摘要列表
        """
        db = SessionLocal()
        try:
            query = db.query(IndustryReport)
            if industry:
                query = query.filter(IndustryReport.industry.contains(industry))
            reports = query.order_by(
                IndustryReport.created_at.desc()
            ).limit(limit).all()

            return [
                {
                    "id": r.id,
                    "industry": r.industry,
                    "location": r.location,
                    "company_count": r.company_count,
                    "avg_capital": r.avg_capital,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in reports
            ]

        except Exception as e:
            logger.error(f"获取报告列表失败: {e}")
            return []
        finally:
            db.close()


industry_insight_service = IndustryInsightService()
