"""
行业洞察报告模块测试
覆盖：报告生成、热门关键词、增长趋势、注册资本解析、边界情况
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from collections import Counter
from datetime import datetime

from app.services.industry_insight import IndustryInsightService


@pytest.fixture
def service():
    """创建服务实例"""
    return IndustryInsightService()


@pytest.fixture
def mock_db_session():
    """模拟数据库会话"""
    session = MagicMock()
    session.commit = MagicMock()
    session.rollback = MagicMock()
    session.add = MagicMock()
    session.close = MagicMock()
    session.query = MagicMock()
    return session


@pytest.fixture
def sample_companies():
    """模拟企业数据"""
    companies = []
    for i in range(15):
        c = MagicMock()
        c.name = f"测试公司{i+1}"
        c.registered_capital = f"{(i+1)*100}万人民币"
        c.lead_score = 80 - i * 3
        c.business_scope = f"软件开发、技术咨询、{i%3}类业务、数据处理"
        c.establishment_date = f"2024-{(i % 12) + 1:02d}-15"
        c.status = "存续"
        companies.append(c)
    return companies


class TestParseCapital:
    """注册资本解析测试"""

    def test_rmb_wan(self, service):
        """解析'万人民币'格式"""
        assert service._parse_capital("1000万人民币") == 1000.0

    def test_rmb_yuan(self, service):
        """解析'元人民币'格式"""
        assert service._parse_capital("10000000元人民币") == 1000.0

    def test_usd_wan(self, service):
        """解析'万美元'格式（按汇率换算）"""
        result = service._parse_capital("500万美元")
        assert result > 0
        assert result == 500.0 * 7.0

    def test_pure_number_wan(self, service):
        """解析纯数字+万格式"""
        assert service._parse_capital("200万") == 200.0

    def test_empty_string(self, service):
        """空字符串返回 0"""
        assert service._parse_capital("") == 0.0

    def test_none_value(self, service):
        """None 返回 0"""
        assert service._parse_capital(None) == 0.0

    def test_unparseable(self, service):
        """无法解析的字符串返回 0"""
        assert service._parse_capital("未知") == 0.0

    def test_large_capital(self, service):
        """大额注册资本"""
        assert service._parse_capital("10000万人民币") == 10000.0


class TestExtractKeywords:
    """经营范围关键词提取测试"""

    def test_basic_extraction(self, service):
        """基本关键词提取"""
        scopes = [
            "软件开发、技术咨询、数据处理",
            "软件开发、系统集成、网络工程",
            "技术咨询、数据处理、云计算服务",
        ]
        result = service._extract_keywords_from_scope(scopes)
        assert len(result) > 0
        words = [w for w, _ in result]
        assert "软件开发" in words
        assert "技术咨询" in words

    def test_empty_scopes(self, service):
        """空经营范围列表"""
        result = service._extract_keywords_from_scope([])
        assert result == []

    def test_none_in_scopes(self, service):
        """经营范围含 None"""
        scopes = [None, "软件开发", None, "技术咨询"]
        result = service._extract_keywords_from_scope(scopes)
        assert len(result) > 0

    def test_frequency_order(self, service):
        """关键词按频率降序排列"""
        scopes = [
            "软件开发、软件开发、技术咨询",
            "软件开发、技术咨询、技术咨询",
            "技术咨询",
        ]
        result = service._extract_keywords_from_scope(scopes)
        if len(result) >= 2:
            assert result[0][1] >= result[1][1]


class TestGetHotKeywords:
    """热门关键词测试"""

    @pytest.mark.asyncio
    async def test_with_data(self, service, mock_db_session, sample_companies):
        """有数据时返回关键词列表"""
        mock_query = MagicMock()
        mock_query.filter = MagicMock(return_value=mock_query)
        mock_query.all = MagicMock(return_value=[
            (c.business_scope,) for c in sample_companies
        ])
        mock_db_session.query = MagicMock(return_value=mock_query)

        with patch("app.services.industry_insight.SessionLocal", return_value=mock_db_session):
            result = await service.get_hot_keywords("科技", top_k=5)
            assert isinstance(result, list)
            assert len(result) <= 5

    @pytest.mark.asyncio
    async def test_no_data(self, service, mock_db_session):
        """无数据时返回空列表"""
        mock_query = MagicMock()
        mock_query.filter = MagicMock(return_value=mock_query)
        mock_query.all = MagicMock(return_value=[])
        mock_db_session.query = MagicMock(return_value=mock_query)

        with patch("app.services.industry_insight.SessionLocal", return_value=mock_db_session):
            result = await service.get_hot_keywords("不存在的行业")
            assert result == []


class TestGetGrowthTrend:
    """增长趋势测试"""

    @pytest.mark.asyncio
    async def test_with_data(self, service, mock_db_session):
        """有数据时返回趋势列表"""
        Row = MagicMock
        rows = []
        for month_str, count_val in [("2024-03", 7), ("2024-02", 5), ("2024-01", 3)]:
            row = MagicMock()
            row.month = month_str
            row.count = count_val
            rows.append(row)

        mock_query = MagicMock()
        mock_query.filter = MagicMock(return_value=mock_query)
        mock_query.group_by = MagicMock(return_value=mock_query)
        mock_query.order_by = MagicMock(return_value=mock_query)
        mock_query.limit = MagicMock(return_value=mock_query)
        mock_query.all = MagicMock(return_value=rows)
        mock_db_session.query = MagicMock(return_value=mock_query)

        with patch("app.services.industry_insight.SessionLocal", return_value=mock_db_session):
            result = await service.get_growth_trend("科技", months=12)
            assert isinstance(result, list)
            assert len(result) == 3
            assert result[0]["month"] == "2024-01"
            assert result[0]["count"] == 3

    @pytest.mark.asyncio
    async def test_no_data(self, service, mock_db_session):
        """无数据时返回空列表"""
        mock_query = MagicMock()
        mock_query.filter = MagicMock(return_value=mock_query)
        mock_query.group_by = MagicMock(return_value=mock_query)
        mock_query.order_by = MagicMock(return_value=mock_query)
        mock_query.all = MagicMock(return_value=[])
        mock_db_session.query = MagicMock(return_value=mock_query)

        with patch("app.services.industry_insight.SessionLocal", return_value=mock_db_session):
            result = await service.get_growth_trend("不存在的行业")
            assert result == []


class TestGenerateReport:
    """报告生成测试"""

    @pytest.mark.asyncio
    async def test_full_report(self, service, mock_db_session, sample_companies):
        """完整报告生成流程"""
        mock_query = MagicMock()
        mock_query.filter = MagicMock(return_value=mock_query)
        mock_query.order_by = MagicMock(return_value=mock_query)
        mock_query.limit = MagicMock(return_value=mock_query)
        mock_query.all = MagicMock(return_value=sample_companies)
        mock_query.count = MagicMock(return_value=15)
        mock_db_session.query = MagicMock(return_value=mock_query)

        mock_llm_response = MagicMock()
        mock_llm_response.success = True
        mock_llm_response.content = "行业分析：该行业处于快速发展期。\n推荐策略：重点关注中大型企业。"

        with patch("app.services.industry_insight.SessionLocal", return_value=mock_db_session), \
             patch("app.services.industry_insight.llm_router") as mock_router, \
             patch.object(service, "get_hot_keywords", new_callable=AsyncMock, return_value=["软件开发", "技术咨询"]), \
             patch.object(service, "get_growth_trend", new_callable=AsyncMock, return_value=[{"month": "2024-01", "count": 5}]):
            mock_router.chat = AsyncMock(return_value=mock_llm_response)
            result = await service.generate_report("科技", location="上海")

            assert result["industry"] == "科技"
            assert result["location"] == "上海"
            assert result["company_count"] == 15
            assert "analysis" in result
            assert "recommendations" in result

    @pytest.mark.asyncio
    async def test_no_companies(self, service, mock_db_session):
        """行业无企业时返回空报告"""
        mock_query = MagicMock()
        mock_query.filter = MagicMock(return_value=mock_query)
        mock_query.count = MagicMock(return_value=0)
        mock_query.all = MagicMock(return_value=[])
        mock_db_session.query = MagicMock(return_value=mock_query)

        with patch("app.services.industry_insight.SessionLocal", return_value=mock_db_session):
            result = await service.generate_report("不存在的行业")

            assert result["company_count"] == 0
            assert result["industry"] == "不存在的行业"

    @pytest.mark.asyncio
    async def test_llm_failure(self, service, mock_db_session, sample_companies):
        """LLM 失败时仍返回数据报告（无分析文本）"""
        mock_query = MagicMock()
        mock_query.filter = MagicMock(return_value=mock_query)
        mock_query.order_by = MagicMock(return_value=mock_query)
        mock_query.limit = MagicMock(return_value=mock_query)
        mock_query.all = MagicMock(return_value=sample_companies)
        mock_query.count = MagicMock(return_value=15)
        mock_db_session.query = MagicMock(return_value=mock_query)

        mock_llm_response = MagicMock()
        mock_llm_response.success = False
        mock_llm_response.error = "API 超时"

        with patch("app.services.industry_insight.SessionLocal", return_value=mock_db_session), \
             patch("app.services.industry_insight.llm_router") as mock_router, \
             patch.object(service, "get_hot_keywords", new_callable=AsyncMock, return_value=["软件开发"]), \
             patch.object(service, "get_growth_trend", new_callable=AsyncMock, return_value=[]):
            mock_router.chat = AsyncMock(return_value=mock_llm_response)
            result = await service.generate_report("科技")

            assert result["company_count"] == 15
            assert result["analysis"] == ""
            assert result["recommendations"] == ""


class TestRouterEndpoints:
    """路由端点测试"""

    @pytest.mark.asyncio
    async def test_report_endpoint(self):
        """POST /api/insight/report 端点"""
        from app.routers.insight import ReportRequest, ReportResponse

        req = ReportRequest(industry="科技", location="上海")
        assert req.industry == "科技"
        assert req.location == "上海"

    @pytest.mark.asyncio
    async def test_report_request_validation(self):
        """报告请求验证"""
        from app.routers.insight import ReportRequest

        req = ReportRequest(industry="科技")
        assert req.location is None

    def test_hot_keywords_response_model(self):
        """热门关键词响应模型"""
        from app.routers.insight import HotKeywordsResponse

        resp = HotKeywordsResponse(
            success=True,
            industry="科技",
            keywords=["软件开发", "技术咨询"],
        )
        assert resp.success is True
        assert len(resp.keywords) == 2

    def test_growth_trend_response_model(self):
        """增长趋势响应模型"""
        from app.routers.insight import GrowthTrendResponse

        resp = GrowthTrendResponse(
            success=True,
            industry="科技",
            trend=[{"month": "2024-01", "count": 5}],
        )
        assert resp.success is True
        assert resp.trend[0]["month"] == "2024-01"
