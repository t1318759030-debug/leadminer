"""
测试多智能体协作搜索
测试: DiscovererAgent, VerifierAgent, ScorerAgent, CollaborativeSearch
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.tools.base import ToolResult, ToolType
from app.tools.registry import ToolRegistry
from app.agents.collaborative_search import (
    AgentResult,
    CollaborativeSearchResult,
    DiscovererAgent,
    VerifierAgent,
    ScorerAgent,
    CollaborativeSearch,
)


# ============================================================================
# AgentResult 测试
# ============================================================================

class TestAgentResult:
    """测试智能体结果"""

    def test_create_success_result(self):
        result = AgentResult(
            agent_name="test",
            success=True,
            data={"key": "value"},
        )
        assert result.agent_name == "test"
        assert result.success is True
        assert result.error is None

    def test_create_error_result(self):
        result = AgentResult(
            agent_name="test",
            success=False,
            data={},
            error="Something went wrong",
        )
        assert result.success is False
        assert result.error == "Something went wrong"


# ============================================================================
# CollaborativeSearchResult 测试
# ============================================================================

class TestCollaborativeSearchResult:
    """测试协作搜索结果"""

    def test_create_result(self):
        result = CollaborativeSearchResult(
            query="test",
            companies=[],
            agents_used=["discoverer"],
        )
        assert result.query == "test"
        assert result.companies == []
        assert "discoverer" in result.agents_used


# ============================================================================
# DiscovererAgent 测试
# ============================================================================

class TestDiscovererAgent:
    """测试发现者智能体"""

    @pytest.mark.asyncio
    async def test_execute_no_tools(self):
        """测试没有可用搜索工具"""
        with patch("app.agents.collaborative_search.tool_registry") as mock_registry:
            mock_registry.get_by_type.return_value = []

            agent = DiscovererAgent()
            result = await agent.execute("test query")

            assert result.success is False
            assert result.data["message"] == "没有可用搜索工具"

    @pytest.mark.asyncio
    async def test_execute_with_tools(self):
        """测试有可用搜索工具"""
        mock_tool = MagicMock()
        mock_tool.name = "test_search"

        with patch("app.agents.collaborative_search.tool_registry") as mock_registry:
            mock_registry.get_by_type.return_value = [mock_tool]

            with patch("app.agents.collaborative_search.ToolExecutor") as MockExecutor:
                mock_executor = AsyncMock()
                mock_executor.execute.return_value = ToolResult(
                    success=True,
                    data={"results": [
                        {"title": "公司A", "url": "http://a.com", "snippet": "描述A"},
                    ]},
                )
                MockExecutor.return_value = mock_executor

                agent = DiscovererAgent()
                result = await agent.execute("test")

                assert result.success is True
                assert result.data["count"] == 1

    @pytest.mark.asyncio
    async def test_execute_deduplicates(self):
        """测试结果去重"""
        mock_tool = MagicMock()
        mock_tool.name = "search"

        with patch("app.agents.collaborative_search.tool_registry") as mock_registry:
            mock_registry.get_by_type.return_value = [mock_tool]

            with patch("app.agents.collaborative_search.ToolExecutor") as MockExecutor:
                mock_executor = AsyncMock()
                mock_executor.execute.return_value = ToolResult(
                    success=True,
                    data={"results": [
                        {"title": "公司A", "url": "http://a.com"},
                        {"title": "公司A", "url": "http://a.com"},  # 重复
                    ]},
                )
                MockExecutor.return_value = mock_executor

                agent = DiscovererAgent()
                result = await agent.execute("test")

                assert result.data["count"] == 1  # 去重后只有 1 条

    @pytest.mark.asyncio
    async def test_execute_handles_tool_exception(self):
        """测试工具异常"""
        mock_tool = MagicMock()
        mock_tool.name = "failing_search"

        with patch("app.agents.collaborative_search.tool_registry") as mock_registry:
            mock_registry.get_by_type.return_value = [mock_tool]

            with patch("app.agents.collaborative_search.ToolExecutor") as MockExecutor:
                mock_executor = AsyncMock()
                mock_executor.execute.side_effect = Exception("Tool error")
                MockExecutor.return_value = mock_executor

                agent = DiscovererAgent()
                result = await agent.execute("test")

                # 即使工具失败，智能体仍应成功（只是结果为空）
                assert result.success is True
                assert result.data["count"] == 0


# ============================================================================
# VerifierAgent 测试
# ============================================================================

class TestVerifierAgent:
    """测试验证者智能体"""

    @pytest.mark.asyncio
    async def test_execute_complete_company(self):
        """测试完整企业信息"""
        agent = VerifierAgent()
        companies = [{
            "title": "北京科技有限公司",
            "url": "http://test.com",
            "snippet": "这是一家科技公司",
        }]

        result = await agent.execute(companies, "北京科技")

        assert result.success is True
        assert result.data["count"] == 1
        verified = result.data["verified_companies"][0]
        # 名称(20) + URL(20) + 描述(10) + 关键词匹配(至少1个=10) = 至少60
        assert verified["verify_score"] >= 50
        assert verified["verify_level"] in ("medium", "high")

    @pytest.mark.asyncio
    async def test_execute_partial_company(self):
        """测试不完整企业信息"""
        agent = VerifierAgent()
        companies = [{
            "title": "公司A",
            "url": "",
            "snippet": "",
        }]

        result = await agent.execute(companies, "公司")

        assert result.success is True
        verified = result.data["verified_companies"][0]
        assert verified["verify_score"] == 30  # 只有名称(20) + 关键词匹配(10)
        assert verified["verify_level"] == "low"

    @pytest.mark.asyncio
    async def test_execute_keyword_matching(self):
        """测试关键词匹配"""
        agent = VerifierAgent()
        companies = [{
            "title": "北京科技有限公司",
            "url": "http://test.com",
            "snippet": "",
        }]

        result = await agent.execute(companies, "北京 科技")

        verified = result.data["verified_companies"][0]
        # 名称(20) + URL(20) + 关键词匹配(2*10=20) = 60
        assert verified["verify_score"] >= 40
        assert verified["verify_level"] in ("medium", "high")

    @pytest.mark.asyncio
    async def test_execute_empty_companies(self):
        """测试空企业列表"""
        agent = VerifierAgent()
        result = await agent.execute([], "test")

        assert result.success is True
        assert result.data["count"] == 0

    @pytest.mark.asyncio
    async def test_execute_preserves_original_data(self):
        """测试保留原始数据"""
        agent = VerifierAgent()
        companies = [{
            "title": "公司A",
            "url": "http://a.com",
            "custom_field": "value",
        }]

        result = await agent.execute(companies, "公司")

        verified = result.data["verified_companies"][0]
        assert verified["custom_field"] == "value"
        assert "verify_score" in verified
        assert "verify_level" in verified
        assert "verify_reasons" in verified


# ============================================================================
# ScorerAgent 测试
# ============================================================================

class TestScorerAgent:
    """测试评分者智能体"""

    @pytest.mark.asyncio
    async def test_execute_no_llm_fallback(self):
        """测试无 LLM 时回退到规则评分"""
        with patch("app.agents.collaborative_search.router") as mock_router:
            mock_router.available_providers = []

            agent = ScorerAgent()
            companies = [
                {"title": "公司A", "verify_score": 80},
                {"title": "公司B", "verify_score": 50},
            ]

            result = await agent.execute(companies, "test")

            assert result.success is True
            assert len(result.data["scored_companies"]) == 2

    @pytest.mark.asyncio
    async def test_execute_rule_based_scoring(self):
        """测试规则评分"""
        agent = ScorerAgent()
        companies = [
            {"title": "公司A", "verify_score": 80, "snippet": "a" * 100},
            {"title": "公司B", "verify_score": 50, "snippet": ""},
        ]

        scored = agent._rule_based_score(companies, "test")

        assert scored[0]["lead_score"] >= scored[1]["lead_score"]  # 降序排列
        # 公司A 有长描述应加分
        assert scored[0]["lead_score"] == 85  # 80 + 5
        assert scored[1]["lead_score"] == 50

    @pytest.mark.asyncio
    async def test_execute_rule_based_score_capped(self):
        """测试规则评分上限为 100"""
        agent = ScorerAgent()
        companies = [
            {"title": "公司A", "verify_score": 120, "snippet": ""},
        ]

        scored = agent._rule_based_score(companies, "test")
        assert scored[0]["lead_score"] == 100  # 上限

    def test_parse_ai_score_json(self):
        """测试解析 AI 评分 JSON"""
        agent = ScorerAgent()
        ai_response = '{"scored_companies": [{"name": "A", "score": 90}]}'
        companies = [{"title": "A"}]

        result = agent._parse_ai_score(ai_response, companies)
        assert len(result) == 1
        assert result[0]["name"] == "A"

    def test_parse_ai_score_invalid_json_fallback(self):
        """测试无效 JSON 回退到规则评分"""
        agent = ScorerAgent()
        ai_response = "not valid json"
        companies = [{"title": "A", "verify_score": 50}]

        result = agent._parse_ai_score(ai_response, companies)
        # 应回退到规则评分
        assert len(result) == 1


# ============================================================================
# CollaborativeSearch 测试
# ============================================================================

class TestCollaborativeSearch:
    """测试协作搜索主控制器"""

    @pytest.mark.asyncio
    async def test_search_empty_discovery(self):
        """测试发现阶段无结果"""
        with patch("app.agents.collaborative_search.DiscovererAgent") as MockDiscoverer:
            mock_discoverer = AsyncMock()
            mock_discoverer.execute.return_value = AgentResult(
                agent_name="discoverer",
                success=False,
                data={"companies": []},
            )
            MockDiscoverer.return_value = mock_discoverer

            with patch("app.agents.collaborative_search.VerifierAgent"):
                with patch("app.agents.collaborative_search.ScorerAgent"):
                    search = CollaborativeSearch()
                    result = await search.search("test")

                    assert result.companies == []
                    assert "discoverer" in result.agents_used

    @pytest.mark.asyncio
    async def test_search_full_pipeline(self):
        """测试完整搜索流程"""
        mock_companies = [
            {"title": "公司A", "url": "http://a.com", "snippet": "描述A"},
        ]

        with patch("app.agents.collaborative_search.DiscovererAgent") as MockDiscoverer:
            mock_discoverer = AsyncMock()
            mock_discoverer.execute.return_value = AgentResult(
                agent_name="discoverer",
                success=True,
                data={"companies": mock_companies, "count": 1},
            )
            MockDiscoverer.return_value = mock_discoverer

            with patch("app.agents.collaborative_search.VerifierAgent") as MockVerifier:
                mock_verifier = AsyncMock()
                mock_verifier.execute.return_value = AgentResult(
                    agent_name="verifier",
                    success=True,
                    data={"verified_companies": mock_companies, "count": 1},
                )
                MockVerifier.return_value = mock_verifier

                with patch("app.agents.collaborative_search.ScorerAgent") as MockScorer:
                    mock_scorer = AsyncMock()
                    mock_scorer.execute.return_value = AgentResult(
                        agent_name="scorer",
                        success=True,
                        data={"scored_companies": mock_companies, "count": 1},
                    )
                    MockScorer.return_value = mock_scorer

                    search = CollaborativeSearch()
                    result = await search.search("test")

                    assert result.companies == mock_companies
                    assert "discoverer" in result.agents_used
                    assert "verifier" in result.agents_used
                    assert "scorer" in result.agents_used
                    assert result.total_time >= 0
                    assert result.discoverer_result is not None
                    assert result.verifier_result is not None
                    assert result.scorer_result is not None
