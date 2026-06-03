"""
竞争情报模块测试
覆盖竞品分析、供应链发现、行业格局、经营范围匹配、边界情况
"""

import pytest
import json
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock

from app.services.competitive_intel import CompetitiveIntelService


@pytest.fixture
def service():
    """创建服务实例"""
    return CompetitiveIntelService()


@pytest.fixture
def mock_company():
    """模拟目标企业"""
    company = MagicMock()
    company.id = 1
    company.name = "测试科技有限公司"
    company.industry = "软件开发"
    city = "深圳"
    company.city = "深圳"
    company.province = "广东"
    company.business_scope = "软件开发；技术咨询；信息系统集成服务；数据处理和存储支持服务"
    company.registered_capital = "1000万人民币"
    company.employee_count = 200
    return company


@pytest.fixture
def mock_competitors():
    """模拟同行业企业列表"""
    companies = []
    for i, (name, scope, capital) in enumerate([
        ("竞品A科技有限公司", "软件开发；信息技术咨询；系统集成", "800万人民币"),
        ("竞品B信息科技有限公司", "软件开发；数据处理；云计算服务", "2000万人民币"),
        ("竞品C网络技术有限公司", "网络技术开发；技术咨询；电子商务", "500万人民币"),
        ("不相关D贸易有限公司", "商品贸易；进出口代理", "3000万人民币"),
    ], start=2):
        c = MagicMock()
        c.id = i
        c.name = name
        c.industry = "软件开发"
        c.city = "深圳"
        c.business_scope = scope
        c.registered_capital = capital
        c.employee_count = 100 + i * 50
        companies.append(c)
    return companies


class TestAnalyzeCompetitors:
    """竞品分析测试"""

    @pytest.mark.asyncio
    async def test_analyze_competitors_success(self, service, mock_company, mock_competitors):
        """正常竞品分析应返回包含竞品列表和分析文本"""
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_company
        mock_db.query.return_value.filter.return_value.all.return_value = mock_competitors

        mock_llm_response = MagicMock()
        mock_llm_response.success = True
        mock_llm_response.content = json.dumps({
            "competitors": [
                {"name": "竞品A科技有限公司", "similarity": 0.85, "reason": "经营范围高度重叠"},
                {"name": "竞品B信息科技有限公司", "similarity": 0.72, "reason": "核心业务相似"},
            ],
            "summary": "测试科技有限公司在软件开发领域面临两家主要竞争对手"
        })

        with patch("app.services.competitive_intel.SessionLocal", return_value=mock_db), \
             patch("app.services.competitive_intel.router") as mock_router:
            mock_router.chat = AsyncMock(return_value=mock_llm_response)
            mock_db.commit = MagicMock()
            mock_db.close = MagicMock()

            result = await service.analyze_competitors(1)

        assert result["success"] is True
        assert "competitors" in result
        assert "analysis" in result

    @pytest.mark.asyncio
    async def test_analyze_competitors_company_not_found(self, service):
        """企业不存在时应返回失败"""
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch("app.services.competitive_intel.SessionLocal", return_value=mock_db):
            mock_db.close = MagicMock()
            result = await service.analyze_competitors(999)

        assert result["success"] is False
        assert "不存在" in result["message"]

    @pytest.mark.asyncio
    async def test_analyze_competitors_no_peers(self, service, mock_company):
        """同行业无其他企业时仍能返回结果"""
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_company
        mock_db.query.return_value.filter.return_value.all.return_value = []

        with patch("app.services.competitive_intel.SessionLocal", return_value=mock_db):
            mock_db.close = MagicMock()
            result = await service.analyze_competitors(1)

        assert result["success"] is True
        assert result["competitors"] == []


class TestFindSupplyChain:
    """供应链发现测试"""

    @pytest.mark.asyncio
    async def test_find_supply_chain_success(self, service, mock_company, mock_competitors):
        """正常供应链发现应返回上下游关系"""
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_company
        mock_db.query.return_value.filter.return_value.all.return_value = mock_competitors

        mock_llm_response = MagicMock()
        mock_llm_response.success = True
        mock_llm_response.content = json.dumps({
            "upstream": [{"name": "竞品C网络技术有限公司", "relation": "supplier", "reason": "提供网络基础设施"}],
            "downstream": [{"name": "竞品A科技有限公司", "relation": "customer", "reason": "使用本公司软件产品"}],
            "partners": []
        })

        with patch("app.services.competitive_intel.SessionLocal", return_value=mock_db), \
             patch("app.services.competitive_intel.router") as mock_router, \
             patch("app.services.competitive_intel.CompanyGraphStore") as mock_graph_cls:
            mock_router.chat = AsyncMock(return_value=mock_llm_response)
            mock_graph = MagicMock()
            mock_graph.get_relations.return_value = []
            mock_graph_cls.return_value = mock_graph
            mock_db.commit = MagicMock()
            mock_db.close = MagicMock()

            result = await service.find_supply_chain(1)

        assert result["success"] is True
        assert "relations" in result

    @pytest.mark.asyncio
    async def test_find_supply_chain_company_not_found(self, service):
        """企业不存在时应返回失败"""
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch("app.services.competitive_intel.SessionLocal", return_value=mock_db):
            mock_db.close = MagicMock()
            result = await service.find_supply_chain(999)

        assert result["success"] is False
        assert "不存在" in result["message"]


class TestGetIndustryLandscape:
    """行业格局分析测试"""

    @pytest.mark.asyncio
    async def test_get_industry_landscape_success(self, service, mock_competitors):
        """正常行业格局分析应返回统计信息"""
        mock_db = MagicMock()
        mock_db.query.return_value.count.return_value = 50
        mock_db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = mock_competitors
        mock_db.query.return_value.filter.return_value.all.return_value = mock_competitors

        with patch("app.services.competitive_intel.SessionLocal", return_value=mock_db):
            mock_db.close = MagicMock()
            result = await service.get_industry_landscape("软件开发", "深圳")

        assert result["success"] is True
        assert "total_count" in result
        assert "top_companies" in result

    @pytest.mark.asyncio
    async def test_get_industry_landscape_no_location(self, service, mock_competitors):
        """不指定地区时也能正常分析"""
        mock_db = MagicMock()
        mock_db.query.return_value.count.return_value = 100
        mock_db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = mock_competitors
        mock_db.query.return_value.filter.return_value.all.return_value = mock_competitors

        with patch("app.services.competitive_intel.SessionLocal", return_value=mock_db):
            mock_db.close = MagicMock()
            result = await service.get_industry_landscape("软件开发")

        assert result["success"] is True


class TestFindSimilarByScope:
    """经营范围关键词匹配测试"""

    def test_find_similar_high_match(self, service):
        """经营范围高度重叠时应排在前面"""
        target_scope = "软件开发；技术咨询；信息系统集成服务"
        companies = [
            {"id": 2, "name": "A公司", "business_scope": "软件开发；信息技术咨询；系统集成", "registered_capital": "500万"},
            {"id": 3, "name": "B公司", "business_scope": "商品贸易；进出口代理", "registered_capital": "1000万"},
        ]
        result = service._find_similar_by_scope(target_scope, companies, top_k=2)

        assert len(result) >= 1
        assert result[0]["name"] == "A公司"
        assert result[0]["similarity_score"] > result[-1]["similarity_score"] if len(result) > 1 else True

    def test_find_similar_no_match(self, service):
        """无匹配企业时返回空列表"""
        target_scope = "软件开发；技术咨询"
        companies = [
            {"id": 2, "name": "贸易公司", "business_scope": "商品贸易；进出口代理", "registered_capital": "500万"},
        ]
        result = service._find_similar_by_scope(target_scope, companies, top_k=5)

        assert all(r["similarity_score"] < 0.3 for r in result)

    def test_find_similar_empty_scope(self, service):
        """目标经营范围为空时返回空列表"""
        result = service._find_similar_by_scope("", [{"id": 1, "name": "X", "business_scope": "开发", "registered_capital": "100万"}])
        assert result == []

    def test_find_similar_empty_companies(self, service):
        """企业列表为空时返回空列表"""
        result = service._find_similar_by_scope("软件开发", [])
        assert result == []

    def test_find_similar_top_k_limit(self, service):
        """top_k 应限制返回数量"""
        target_scope = "软件开发"
        companies = [
            {"id": i, "name": f"公司{i}", "business_scope": "软件开发；技术咨询", "registered_capital": "100万"}
            for i in range(10)
        ]
        result = service._find_similar_by_scope(target_scope, companies, top_k=3)
        assert len(result) <= 3


class TestEdgeCases:
    """边界情况测试"""

    @pytest.mark.asyncio
    async def test_analyze_competitors_llm_failure(self, service, mock_company, mock_competitors):
        """LLM 调用失败时应降级为关键词匹配"""
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_company
        mock_db.query.return_value.filter.return_value.all.return_value = mock_competitors

        mock_llm_response = MagicMock()
        mock_llm_response.success = False
        mock_llm_response.error = "API 超时"

        with patch("app.services.competitive_intel.SessionLocal", return_value=mock_db), \
             patch("app.services.competitive_intel.router") as mock_router:
            mock_router.chat = AsyncMock(return_value=mock_llm_response)
            mock_db.commit = MagicMock()
            mock_db.close = MagicMock()

            result = await service.analyze_competitors(1)

        assert result["success"] is True
        assert "competitors" in result

    @pytest.mark.asyncio
    async def test_analyze_competitors_no_business_scope(self, service):
        """目标企业无经营范围时应返回提示"""
        company = MagicMock()
        company.id = 1
        company.name = "无经营范围公司"
        company.industry = "软件开发"
        company.city = "深圳"
        company.business_scope = None

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = company
        mock_db.query.return_value.filter.return_value.all.return_value = []

        with patch("app.services.competitive_intel.SessionLocal", return_value=mock_db):
            mock_db.close = MagicMock()
            result = await service.analyze_competitors(1)

        assert result["success"] is True

    def test_find_similar_with_none_scope(self, service):
        """企业经营范围为 None 时不应报错"""
        companies = [
            {"id": 1, "name": "公司A", "business_scope": None, "registered_capital": "100万"},
        ]
        result = service._find_similar_by_scope("软件开发", companies)
        assert isinstance(result, list)
