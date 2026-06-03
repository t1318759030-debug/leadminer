"""搜索质量反思器测试"""

import pytest
import asyncio

from app.agents.search_reflector import SearchReflectorAgent, ReflectorResult


@pytest.fixture
def reflector():
    return SearchReflectorAgent()


@pytest.fixture
def sample_results():
    return [
        {
            "title": "测试科技有限公司",
            "url": "https://example.com/1",
            "snippet": "这是一家专注于人工智能和软件开发的企业",
            "source": "bing",
        },
        {
            "title": "北京数据分析公司",
            "url": "https://example.com/2",
            "snippet": "提供大数据分析和企业智能化转型服务",
            "source": "duckduckgo",
        },
        {
            "title": "深圳AI解决方案",
            "url": "https://example.com/3",
            "snippet": "AI驱动的企业级解决方案提供商",
            "source": "bing",
        },
    ]


@pytest.fixture
def sample_log():
    return [
        {"tool": "bing_search", "duration": 2.5, "results": 15},
        {"tool": "duckduckgo_search", "duration": 1.8, "results": 10},
    ]


class TestSearchReflectorAgent:
    @pytest.mark.asyncio
    async def test_execute_basic(self, reflector, sample_results):
        result = await reflector.execute(
            query="AI 软件公司",
            search_results=sample_results,
        )
        assert result.success is True
        assert 0 <= result.coverage_score <= 100
        assert 0 <= result.precision_score <= 100
        assert 0 <= result.efficiency_score <= 100
        assert 0 <= result.overall_score <= 100
        assert len(result.suggestions) > 0

    @pytest.mark.asyncio
    async def test_execute_with_log(self, reflector, sample_results, sample_log):
        result = await reflector.execute(
            query="AI 软件公司",
            search_results=sample_results,
            execution_log=sample_log,
        )
        assert result.success is True

    @pytest.mark.asyncio
    async def test_execute_empty_results(self, reflector):
        result = await reflector.execute(
            query="不存在的公司",
            search_results=[],
        )
        assert result.success is True
        assert result.precision_score == 0.0
        assert "结果为空" in str(result.suggestions)

    @pytest.mark.asyncio
    async def test_execute_with_feedback(self, reflector, sample_results):
        result = await reflector.execute(
            query="AI 公司",
            search_results=sample_results,
            user_feedback="结果不够精准",
        )
        assert result.success is True

    @pytest.mark.asyncio
    async def test_execute_exception(self, reflector):
        # 模拟向量记忆不可用的情况
        result = await reflector.execute(
            query="test",
            search_results=None,  # 传入 None 触发异常
        )
        # 应该捕获异常并返回失败状态
        assert result.success is False
        assert result.error is not None


class TestScoringFunctions:
    def test_score_coverage_high(self, reflector, sample_results, sample_log):
        score = reflector._score_coverage(sample_results, sample_log)
        assert 0 <= score <= 100

    def test_score_coverage_empty(self, reflector):
        score = reflector._score_coverage([], [])
        assert score <= 30  # 没有结果，分数应该较低

    def test_score_precision_match(self, reflector, sample_results):
        score = reflector._score_precision(sample_results, "AI 软件")
        assert 0 <= score <= 100

    def test_score_precision_no_match(self, reflector):
        results = [{"title": "完全无关的餐厅", "snippet": "好吃的川菜"}]
        score = reflector._score_precision(results, "AI 科技公司")
        assert score == 0.0

    def test_score_precision_empty_results(self, reflector):
        score = reflector._score_precision([], "任何查询")
        assert score == 0.0

    def test_score_efficiency_fast(self, reflector):
        log = [{"duration": 2.0}, {"duration": 1.5}]
        score = reflector._score_efficiency(log)
        assert 0 <= score <= 100

    def test_score_efficiency_slow(self, reflector):
        log = [{"duration": 30.0}, {"duration": 40.0}, {"duration": 20.0}]
        score = reflector._score_efficiency(log)
        assert 0 <= score <= 100

    def test_score_efficiency_with_errors(self, reflector):
        log = [{"duration": 10.0, "error": True}, {"duration": 15.0, "error": True}, {"duration": 20.0, "error": True}]
        score = reflector._score_efficiency(log)
        # 总耗时 45s -> time_score = max(0, 50-45) = 5, error_penalty = 3*10 = 30
        # score = 5 + 50 - 30 = 25
        assert score < 50  # 错误惩罚

    def test_score_efficiency_no_log(self, reflector):
        score = reflector._score_efficiency(None)
        assert score == 60.0  # 基础分

    def test_suggestions_low_coverage(self, reflector):
        suggestions = reflector._generate_suggestions(
            coverage=30, precision=80, efficiency=80, results=[{"title": "test"}]
        )
        assert any("数据源" in s for s in suggestions)
        assert any("关键词" in s for s in suggestions)

    def test_suggestions_low_precision(self, reflector):
        suggestions = reflector._generate_suggestions(
            coverage=80, precision=30, efficiency=80, results=[{"title": "test"}]
        )
        assert any("关键词" in s for s in suggestions)

    def test_suggestions_low_efficiency(self, reflector):
        suggestions = reflector._generate_suggestions(
            coverage=80, precision=80, efficiency=30, results=[{"title": "test"}]
        )
        assert any("并行" in s or "缓存" in s for s in suggestions)

    def test_suggestions_good(self, reflector):
        suggestions = reflector._generate_suggestions(
            coverage=90, precision=90, efficiency=90, results=[{"title": "test"}]
        )
        assert "无需特别优化" in str(suggestions)

    def test_suggestions_empty_results(self, reflector):
        suggestions = reflector._generate_suggestions(
            coverage=50, precision=0, efficiency=60, results=[]
        )
        assert any("结果为空" in s for s in suggestions)

    def test_suggestions_too_many_results(self, reflector):
        many_results = [{"title": f"test{i}"} for i in range(60)]
        suggestions = reflector._generate_suggestions(
            coverage=80, precision=70, efficiency=70, results=many_results
        )
        assert any("结果过多" in s for s in suggestions)
