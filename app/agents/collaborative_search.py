"""
多智能体协作搜索
模仿 PentAGI 的多智能体系统（14 种 Agent）

针对 xiaoshougognju 场景简化为 3 个专业角色：
1. Discoverer（发现者）: 多平台并行搜索，尽可能多地找到企业
2. Verifier（验证者）: 交叉验证信息，评估可信度
3. Scorer（评分者）: AI 打分排序，输出高质量线索

工作流：
用户输入关键词 → Discoverer 搜索 → Verifier 验证 → Scorer 评分 → 输出结果
"""

import asyncio
from typing import Optional
from dataclasses import dataclass, field
from loguru import logger

from app.tools.registry import registry as tool_registry
from app.tools.executor import ToolExecutor
from app.tools.base import ToolResult
from app.llm.providers import LLMMessage, router
from app.llm.prompt_engine import prompt_engine


@dataclass
class AgentResult:
    """智能体执行结果"""
    agent_name: str
    success: bool
    data: dict
    error: Optional[str] = None
    execution_time: float = 0.0


@dataclass
class CollaborativeSearchResult:
    """协作搜索最终结果"""
    query: str
    companies: list[dict]
    agents_used: list[str]
    total_time: float = 0.0
    discoverer_result: Optional[AgentResult] = None
    verifier_result: Optional[AgentResult] = None
    scorer_result: Optional[AgentResult] = None


class DiscovererAgent:
    """
    发现者智能体
    职责：调用搜索工具，尽可能多地找到相关企业
    """

    name = "discoverer"

    async def execute(self, query: str) -> AgentResult:
        import time
        start = time.monotonic()
        logger.info(f"[发现者] 开始搜索: {query}")

        # 调用工具注册表中的搜索工具
        executor = ToolExecutor(tool_registry)
        all_companies = []

        # 并发执行所有可用的搜索工具
        search_tools = tool_registry.get_by_type("search_network")
        if not search_tools:
            # 如果没有注册工具，返回模拟结果
            logger.warning("[发现者] 没有可用的搜索工具")
            return AgentResult(
                agent_name=self.name,
                success=False,
                data={"companies": [], "message": "没有可用搜索工具"},
                execution_time=time.monotonic() - start,
            )

        tasks = []
        for tool in search_tools:
            task = executor.execute(tool.name, query=query, num_results=20)
            tasks.append((tool.name, task))

        results = await asyncio.gather(
            *[t for _, t in tasks],
            return_exceptions=True,
        )

        for (tool_name, _), result in zip(tasks, results):
            if isinstance(result, Exception):
                logger.error(f"[发现者] 工具 {tool_name} 异常: {result}")
                continue
            if result.success and result.data:
                companies = result.data.get("results", [])
                all_companies.extend(companies)
                logger.info(f"[发现者] {tool_name} 找到 {len(companies)} 条结果")

        # 去重
        seen = set()
        unique_companies = []
        for company in all_companies:
            key = company.get("title", "") + company.get("url", "")
            if key not in seen:
                seen.add(key)
                unique_companies.append(company)

        logger.info(f"[发现者] 共找到 {len(unique_companies)} 家不重复企业")

        return AgentResult(
            agent_name=self.name,
            success=True,
            data={"companies": unique_companies, "count": len(unique_companies)},
            execution_time=time.monotonic() - start,
        )


class VerifierAgent:
    """
    验证者智能体
    职责：交叉验证企业信息，评估可信度
    """

    name = "verifier"

    async def execute(self, companies: list[dict], query: str) -> AgentResult:
        import time
        start = time.monotonic()
        logger.info(f"[验证者] 开始验证 {len(companies)} 家企业")

        verified = []
        for company in companies:
            score = 0
            reasons = []

            # 1. 基础信息完整性检查
            has_name = bool(company.get("title") or company.get("name"))
            has_url = bool(company.get("url"))
            has_snippet = bool(company.get("snippet"))

            if has_name:
                score += 20
                reasons.append("有企业名称")
            if has_url:
                score += 20
                reasons.append("有来源链接")
            if has_snippet:
                score += 10
                reasons.append("有描述信息")

            # 2. 关键词匹配度
            name = (company.get("title") or company.get("name") or "").lower()
            query_words = query.lower().split()
            match_count = sum(1 for w in query_words if w in name)
            if match_count > 0:
                score += min(match_count * 10, 30)
                reasons.append(f"关键词匹配 {match_count} 个")

            # 3. 可信度评级
            if score >= 70:
                level = "high"
            elif score >= 40:
                level = "medium"
            else:
                level = "low"

            verified.append({
                **company,
                "verify_score": score,
                "verify_level": level,
                "verify_reasons": reasons,
            })

        logger.info(f"[验证者] 验证完成: 高可信 {sum(1 for v in verified if v['verify_level'] == 'high')} 家")

        return AgentResult(
            agent_name=self.name,
            success=True,
            data={"verified_companies": verified, "count": len(verified)},
            execution_time=time.monotonic() - start,
        )


class ScorerAgent:
    """
    评分者智能体
    职责：使用 AI 对企业线索进行深度评分排序
    """

    name = "scorer"

    async def execute(self, companies: list[dict], query: str) -> AgentResult:
        import time
        start = time.monotonic()
        logger.info(f"[评分者] 开始 AI 评分 {len(companies)} 家企业")

        # 如果 LLM 不可用，使用规则评分
        if not router.available_providers:
            logger.warning("[评分者] LLM 不可用，使用规则评分")
            scored = self._rule_based_score(companies, query)
            return AgentResult(
                agent_name=self.name,
                success=True,
                data={"scored_companies": scored},
                execution_time=time.monotonic() - start,
            )

        # AI 评分（取 top 10，避免 token 过多）
        top_companies = companies[:10]
        company_descriptions = "\n".join(
            f"{i+1}. {c.get('title', c.get('name', '未知'))}: {c.get('snippet', '无描述')}"
            for i, c in enumerate(top_companies)
        )

        try:
            template = prompt_engine.render("lead_scoring", companies=company_descriptions, query=query)
            messages = [LLMMessage(role="user", content=template)]
            response = await router.chat(messages, temperature=0.3)

            # 解析 AI 评分结果
            scored = self._parse_ai_score(response.content, top_companies)
        except Exception as e:
            logger.error(f"[评分者] AI 评分失败: {e}，回退到规则评分")
            scored = self._rule_based_score(companies, query)

        logger.info(f"[评分者] AI 评分完成")

        return AgentResult(
            agent_name=self.name,
            success=True,
            data={"scored_companies": scored},
            execution_time=time.monotonic() - start,
        )

    def _rule_based_score(self, companies: list[dict], query: str) -> list[dict]:
        """规则评分（LLM 不可用时的回退方案）"""
        scored = []
        for company in companies:
            score = company.get("verify_score", 0)
            # 如果有额外描述信息加分
            if company.get("snippet") and len(company.get("snippet", "")) > 50:
                score += 5
            scored.append({**company, "lead_score": min(score, 100)})

        # 按分数降序
        scored.sort(key=lambda x: x.get("lead_score", 0), reverse=True)
        return scored

    def _parse_ai_score(self, ai_response: str, companies: list[dict]) -> list[dict]:
        """解析 AI 评分结果（简化版）"""
        import json
        try:
            # 尝试解析 JSON
            # 从响应中提取 JSON 部分
            import re
            json_match = re.search(r"\{.*\}", ai_response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                return data.get("scored_companies", [])
        except Exception:
            pass

        # 解析失败，回退到规则评分
        return self._rule_based_score(companies, "")


class CollaborativeSearch:
    """
    协作搜索主控制器

    编排 3 个智能体：发现者 → 验证者 → 评分者
    """

    def __init__(self):
        self.discoverer = DiscovererAgent()
        self.verifier = VerifierAgent()
        self.scorer = ScorerAgent()

    async def search(self, query: str) -> CollaborativeSearchResult:
        """
        执行协作搜索

        Args:
            query: 搜索关键词

        Returns:
            CollaborativeSearchResult: 最终结果
        """
        import time
        total_start = time.monotonic()
        logger.info(f"开始协作搜索: {query}")

        # 阶段 1: 发现
        discoverer_result = await self.discoverer.execute(query)
        if not discoverer_result.success:
            return CollaborativeSearchResult(
                query=query,
                companies=[],
                agents_used=["discoverer"],
                discoverer_result=discoverer_result,
                total_time=time.monotonic() - total_start,
            )

        companies = discoverer_result.data.get("companies", [])
        if not companies:
            return CollaborativeSearchResult(
                query=query,
                companies=[],
                agents_used=["discoverer"],
                discoverer_result=discoverer_result,
                total_time=time.monotonic() - total_start,
            )

        # 阶段 2: 验证
        verifier_result = await self.verifier.execute(companies, query)
        verified_companies = verifier_result.data.get("verified_companies", [])

        # 阶段 3: 评分
        scorer_result = await self.scorer.execute(verified_companies, query)
        scored_companies = scorer_result.data.get("scored_companies", [])

        total_time = time.monotonic() - total_start
        logger.info(f"协作搜索完成: {query}，耗时 {total_time:.2f}s，结果 {len(scored_companies)} 条")

        return CollaborativeSearchResult(
            query=query,
            companies=scored_companies,
            agents_used=["discoverer", "verifier", "scorer"],
            discoverer_result=discoverer_result,
            verifier_result=verifier_result,
            scorer_result=scorer_result,
            total_time=total_time,
        )
