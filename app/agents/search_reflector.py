"""
搜索质量反思器智能体
借鉴 PentAGI 的 reflector.tmpl 设计

职责：
1. 评估搜索覆盖率（数据源使用率、遗漏检测）
2. 评估结果精准度（有效线索 vs 噪音）
3. 评估搜索效率（耗时、冗余步骤）
4. 生成改进建议（下次如何做得更好）
5. 将经验存入向量记忆

使用场景：
- 协作搜索完成后自动调用
- 用户反馈搜索结果不理想时触发
- 定期评估历史搜索质量
"""

import time
import json
from typing import Optional
from dataclasses import dataclass
from loguru import logger

from app.llm.providers import LLMMessage, router
from app.llm.prompt_engine import prompt_engine
from app.tools.tools.memory import vector_memory


@dataclass
class ReflectorResult:
    """反思结果"""
    success: bool
    coverage_score: float = 0.0       # 覆盖率 0-100
    precision_score: float = 0.0     # 精准度 0-100
    efficiency_score: float = 0.0    # 效率 0-100
    overall_score: float = 0.0       # 综合评分 0-100
    suggestions: list[str] = None    # 改进建议
    error: Optional[str] = None


class SearchReflectorAgent:
    """
    搜索质量反思器

    借鉴 PentAGI reflector 的设计：
    - 分析搜索执行日志
    - 对比最终结果与用户期望
    - 评估 3 个维度：覆盖率、精准度、效率
    - 输出具体改进建议
    - 自动存入经验记忆
    """

    name = "reflector"

    async def execute(
        self,
        query: str,
        search_results: list[dict],
        execution_log: Optional[list[dict]] = None,
        user_feedback: Optional[str] = None,
    ) -> ReflectorResult:
        """
        执行搜索质量反思

        Args:
            query: 原始搜索词
            search_results: 搜索结果列表
            execution_log: 搜索执行日志（可选）
            user_feedback: 用户反馈（可选）

        Returns:
            ReflectorResult: 反思结果
        """
        start = time.monotonic()
        logger.info(f"[反思器] 开始评估搜索质量: {query}")

        try:
            # 规则评分
            coverage = self._score_coverage(search_results, execution_log)
            precision = self._score_precision(search_results, query)
            efficiency = self._score_efficiency(execution_log)
            overall = round((coverage + precision + efficiency) / 3, 1)
            suggestions = self._generate_suggestions(coverage, precision, efficiency, search_results)

            # 存入经验记忆
            self._save_to_memory(query, coverage, precision, efficiency, suggestions)

            elapsed = time.monotonic() - start
            logger.info(f"[反思器] 评估完成: 覆盖={coverage}, 精准={precision}, 效率={efficiency}, 综合={overall}")

            return ReflectorResult(
                success=True,
                coverage_score=coverage,
                precision_score=precision,
                efficiency_score=efficiency,
                overall_score=overall,
                suggestions=suggestions,
            )

        except Exception as e:
            logger.error(f"[反思器] 评估失败: {e}")
            return ReflectorResult(success=False, error=str(e))

    def _score_coverage(self, results: list[dict], log: Optional[list[dict]]) -> float:
        """覆盖率评分：数据源数量、结果数量、信息完整度"""
        score = 0.0

        # 数据源多样性（最多 40 分）
        sources = set()
        for r in results:
            if r.get("source"):
                sources.add(r["source"])
        score += min(len(sources) * 13, 40)

        # 结果数量（最多 30 分）
        count = len(results)
        if count >= 20:
            score += 30
        elif count >= 10:
            score += 20
        elif count >= 5:
            score += 10

        # 信息完整度（最多 30 分）
        complete = 0
        for r in results:
            fields = ["title", "url", "snippet"]
            if all(r.get(f) for f in fields):
                complete += 1
        if results:
            score += (complete / len(results)) * 30

        return round(min(score, 100), 1)

    def _score_precision(self, results: list[dict], query: str) -> float:
        """精准度评分：关键词匹配度、结果相关性"""
        if not results:
            return 0.0

        score = 0.0
        query_words = query.lower().split()

        for r in results:
            text = f"{r.get('title', '')} {r.get('snippet', '')}".lower()
            match = sum(1 for w in query_words if w in text)
            if match > 0:
                score += (match / len(query_words)) * 100

        return round(min(score / len(results), 100), 1)

    def _score_efficiency(self, log: Optional[list[dict]]) -> float:
        """效率评分：基于执行日志的耗时分析"""
        if not log:
            return 60.0  # 无日志时给基础分

        total_time = sum(entry.get("duration", 0) for entry in log)
        errors = sum(1 for entry in log if entry.get("error"))

        # 耗时评分（<10s=满分，>60s=0分）
        time_score = max(0, 50 - total_time)

        # 错误惩罚
        error_penalty = errors * 10

        return round(max(0, time_score + 50 - error_penalty), 1)

    def _generate_suggestions(
        self, coverage: float, precision: float, efficiency: float, results: list[dict]
    ) -> list[str]:
        """生成改进建议"""
        suggestions = []

        if coverage < 60:
            suggestions.append("增加数据源：尝试使用更多搜索引擎（Google/Tavily/SearXNG）")
            suggestions.append("扩大关键词范围：尝试同义词、行业术语、公司别称")

        if precision < 60:
            suggestions.append("优化关键词：使用更精确的行业限定词和地区限定词")
            suggestions.append("添加筛选条件：注册资本、成立时间、经营状态")

        if efficiency < 60:
            suggestions.append("并行搜索：将串行搜索改为并发执行减少总耗时")
            suggestions.append("缓存历史结果：复用相似查询的结果避免重复搜索")

        if len(results) == 0:
            suggestions.append("结果为空：检查关键词拼写、尝试更宽泛的搜索词")
        elif len(results) > 50:
            suggestions.append("结果过多：添加更多筛选条件缩小范围")

        if not suggestions:
            suggestions.append("搜索质量良好，无需特别优化")

        return suggestions

    def _save_to_memory(
        self, query: str, coverage: float, precision: float, efficiency: float, suggestions: list[str]
    ):
        """将搜索经验存入向量记忆"""
        try:
            experience = {
                "query": query,
                "type": "search_experience",
                "coverage": coverage,
                "precision": precision,
                "efficiency": efficiency,
                "suggestions": suggestions,
            }
            vector_memory.store(json.dumps(experience, ensure_ascii=False))
        except Exception as e:
            logger.warning(f"[反思器] 记忆保存失败: {e}")
