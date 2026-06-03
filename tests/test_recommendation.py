"""
AI 推荐引擎测试
覆盖：相似企业推荐、画像推荐、线索画像分析、相似度计算、边界情况
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.recommendation import RecommendationService
from app.services.common.capital_parser import parse_capital
from app.services.common.scope_analyzer import extract_scope_keywords
from app.services.common.industry_taxonomy import industry_similarity, normalize_industry
from app.services.common.scoring import weighted_score


class TestCalculateSimilarity:
    """相似度计算测试"""

    @pytest.fixture
    def service(self):
        return RecommendationService()

    def test_identical_companies(self, service):
        """完全相同的企业，相似度应为 1.0"""
        company = {
            "industry": "科技",
            "province": "上海",
            "city": "上海",
            "registered_capital": "1000万人民币",
            "business_scope": "软件开发；技术咨询",
        }
        score = service._calc_subscores(company, company)
        combined = service._combine_subscores(score)
        assert combined == 1.0

    def test_completely_different(self, service):
        """完全不同的企业，相似度应接近 0"""
        company_a = {
            "industry": "科技",
            "province": "上海",
            "city": "上海",
            "registered_capital": "1000万人民币",
            "business_scope": "软件开发；技术咨询",
        }
        company_b = {
            "industry": "餐饮",
            "province": "四川",
            "city": "成都",
            "registered_capital": "10万人民币",
            "business_scope": "餐饮服务；食品销售",
        }
        score = service._calc_subscores(company_a, company_b)
        combined = service._combine_subscores(score)
        assert 0.0 <= combined < 0.3

    def test_same_industry_different_city(self, service):
        """同行业不同城市，行业维度满分、地区维度零分"""
        company_a = {
            "industry": "科技",
            "province": "上海",
            "city": "上海",
            "registered_capital": "1000万人民币",
            "business_scope": "软件开发；技术咨询",
        }
        company_b = {
            "industry": "科技",
            "province": "北京",
            "city": "北京",
            "registered_capital": "800万人民币",
            "business_scope": "软件开发；技术服务",
        }
        score = service._calc_subscores(company_a, company_b)
        combined = service._combine_subscores(score)
        assert 0.3 <= combined <= 0.8

    def test_same_city_different_industry(self, service):
        """同城市不同行业，地区维度满分、行业维度零分"""
        company_a = {
            "industry": "科技",
            "province": "上海",
            "city": "上海",
            "registered_capital": "1000万人民币",
            "business_scope": "软件开发",
        }
        company_b = {
            "industry": "金融",
            "province": "上海",
            "city": "上海",
            "registered_capital": "5000万人民币",
            "business_scope": "金融信息服务",
        }
        score = service._calc_subscores(company_a, company_b)
        combined = service._combine_subscores(score)
        assert 0.1 <= combined <= 0.5

    def test_missing_fields(self, service):
        """缺少字段时不应崩溃，返回合理分数"""
        company_a = {"industry": "科技"}
        company_b = {"industry": "科技", "province": "上海", "city": "上海"}
        score = service._calc_subscores(company_a, company_b)
        combined = service._combine_subscores(score)
        assert 0.0 <= combined <= 1.0

    def test_empty_dicts(self, service):
        """空字典时相似度应为 0"""
        score = service._calc_subscores({}, {})
        combined = service._combine_subscores(score)
        assert combined == 0.0

    def test_none_values(self, service):
        """字段值为 None 时不应崩溃"""
        company_a = {"industry": None, "province": None, "city": None}
        company_b = {"industry": "科技", "province": "上海", "city": "上海"}
        score = service._calc_subscores(company_a, company_b)
        combined = service._combine_subscores(score)
        assert 0.0 <= combined <= 1.0

    def test_capital_similarity(self, service):
        """注册资本相近的企业，资本维度得分高"""
        company_a = {
            "industry": "科技",
            "registered_capital": "1000万人民币",
        }
        company_b = {
            "industry": "科技",
            "registered_capital": "1200万人民币",
        }
        company_c = {
            "industry": "科技",
            "registered_capital": "1亿人民币",
        }
        score_close = service._calc_subscores(company_a, company_b)
        score_far = service._calc_subscores(company_a, company_c)
        combined_close = service._combine_subscores(score_close)
        combined_far = service._combine_subscores(score_far)
        assert combined_close > combined_far


class TestRecommendSimilar:
    """推荐相似企业测试"""

    @pytest.fixture
    def service(self):
        return RecommendationService()

    @pytest.fixture
    def mock_company(self):
        company = MagicMock()
        company.id = 1
        company.name = "测试科技有限公司"
        company.industry = "科技"
        company.province = "上海"
        company.city = "上海"
        company.registered_capital = "1000万人民币"
        company.business_scope = "软件开发；技术咨询；技术服务"
        return company

    @pytest.mark.asyncio
    async def test_recommend_similar_success(self, service, mock_company):
        """正常推荐相似企业"""
        mock_candidate = MagicMock()
        mock_candidate.id = 2
        mock_candidate.name = "类似科技有限公司"
        mock_candidate.industry = "科技"
        mock_candidate.province = "上海"
        mock_candidate.city = "上海"
        mock_candidate.registered_capital = "800万人民币"
        mock_candidate.business_scope = "软件开发；技术开发"
        mock_candidate.lead_score = 70
        mock_candidate.match_reason = None

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_company

        mock_llm = AsyncMock()
        mock_llm.chat.return_value = MagicMock(
            content='{"similarity": 0.85, "reason": "经营范围高度相似"}',
            success=True,
        )

        with patch("app.services.recommendation.SessionLocal", return_value=mock_db), \
             patch("app.services.recommendation.router", mock_llm), \
             patch.object(service, "_find_candidates", return_value=[mock_candidate]), \
             patch.object(service, "_get_lead_company_ids", return_value=set()):
            result = await service.recommend_similar(company_id=1, limit=10)

        assert isinstance(result, list)
        assert len(result) >= 1
        assert result[0]["company_id"] == 2

    @pytest.mark.asyncio
    async def test_recommend_similar_company_not_found(self, service):
        """目标企业不存在时返回空列表"""
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch("app.services.recommendation.SessionLocal", return_value=mock_db):
            result = await service.recommend_similar(company_id=999)

        assert result == []

    @pytest.mark.asyncio
    async def test_recommend_similar_no_candidates(self, service, mock_company):
        """无候选企业时返回空列表"""
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_company

        with patch("app.services.recommendation.SessionLocal", return_value=mock_db), \
             patch.object(service, "_find_candidates", return_value=[]), \
             patch.object(service, "_get_lead_company_ids", return_value=set()):
            result = await service.recommend_similar(company_id=1)

        assert result == []

    @pytest.mark.asyncio
    async def test_recommend_similar_excludes_lead_companies(self, service, mock_company):
        """推荐结果排除已在线索管理中的企业"""
        mock_candidate = MagicMock()
        mock_candidate.id = 2
        mock_candidate.name = "已在线索中的公司"
        mock_candidate.industry = "科技"
        mock_candidate.province = "上海"
        mock_candidate.city = "上海"
        mock_candidate.registered_capital = "800万人民币"
        mock_candidate.business_scope = "软件开发"
        mock_candidate.lead_score = 50
        mock_candidate.match_reason = None

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_company

        with patch("app.services.recommendation.SessionLocal", return_value=mock_db), \
             patch.object(service, "_find_candidates", return_value=[mock_candidate]), \
             patch.object(service, "_get_lead_company_ids", return_value={2}):
            result = await service.recommend_similar(company_id=1)

        company_ids = [r["company_id"] for r in result]
        assert 2 not in company_ids

    @pytest.mark.asyncio
    async def test_recommend_similar_llm_failure(self, service, mock_company):
        """LLM 调用失败时仍能返回基于规则的结果"""
        mock_candidate = MagicMock()
        mock_candidate.id = 2
        mock_candidate.name = "测试公司"
        mock_candidate.industry = "科技"
        mock_candidate.province = "上海"
        mock_candidate.city = "上海"
        mock_candidate.registered_capital = "1000万人民币"
        mock_candidate.business_scope = "软件开发"
        mock_candidate.lead_score = 60
        mock_candidate.match_reason = None

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_company

        mock_llm = AsyncMock()
        mock_llm.chat.return_value = MagicMock(content="", success=False, error="timeout")

        with patch("app.services.recommendation.SessionLocal", return_value=mock_db), \
             patch("app.services.recommendation.router", mock_llm), \
             patch.object(service, "_find_candidates", return_value=[mock_candidate]), \
             patch.object(service, "_get_lead_company_ids", return_value=set()):
            result = await service.recommend_similar(company_id=1)

        assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_recommend_similar_respects_limit(self, service, mock_company):
        """推荐结果不超过 limit"""
        candidates = []
        for i in range(20):
            c = MagicMock()
            c.id = i + 10
            c.name = f"公司{i}"
            c.industry = "科技"
            c.province = "上海"
            c.city = "上海"
            c.registered_capital = "500万人民币"
            c.business_scope = "软件开发"
            c.lead_score = 50
            c.match_reason = None
            candidates.append(c)

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_company

        mock_llm = AsyncMock()
        mock_llm.chat.return_value = MagicMock(
            content='{"similarity": 0.5, "reason": "行业相同"}',
            success=True,
        )

        with patch("app.services.recommendation.SessionLocal", return_value=mock_db), \
             patch("app.services.recommendation.router", mock_llm), \
             patch.object(service, "_find_candidates", return_value=candidates), \
             patch.object(service, "_get_lead_company_ids", return_value=set()):
            result = await service.recommend_similar(company_id=1, limit=5)

        assert len(result) <= 5


class TestRecommendByProfile:
    """基于画像推荐测试"""

    @pytest.fixture
    def service(self):
        return RecommendationService()

    @pytest.mark.asyncio
    async def test_recommend_by_profile_success(self, service):
        """基于画像正常推荐"""
        mock_won_company = MagicMock()
        mock_won_company.id = 10
        mock_won_company.name = "成交公司A"
        mock_won_company.industry = "科技"
        mock_won_company.province = "上海"
        mock_won_company.city = "上海"
        mock_won_company.registered_capital = "1000万人民币"
        mock_won_company.business_scope = "软件开发"

        mock_candidate = MagicMock()
        mock_candidate.id = 20
        mock_candidate.name = "推荐公司B"
        mock_candidate.industry = "科技"
        mock_candidate.province = "上海"
        mock_candidate.city = "上海"
        mock_candidate.registered_capital = "900万人民币"
        mock_candidate.business_scope = "软件开发；技术咨询"
        mock_candidate.lead_score = 65
        mock_candidate.match_reason = None

        mock_db = MagicMock()

        with patch("app.services.recommendation.SessionLocal", return_value=mock_db), \
             patch.object(service, "_get_won_profiles", return_value=[{
                 "industry": "科技", "province": "上海", "city": "上海",
                 "registered_capital": "1000万人民币", "business_scope": "软件开发",
             }]), \
             patch.object(service, "_search_by_profile", return_value=[mock_candidate]), \
             patch.object(service, "_get_lead_company_ids", return_value=set()):
            result = await service.recommend_by_profile(
                industry="科技", location="上海", limit=10
            )

        assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_recommend_by_profile_no_won_leads(self, service):
        """无成交线索时仍能基于参数推荐"""
        mock_candidate = MagicMock()
        mock_candidate.id = 20
        mock_candidate.name = "推荐公司"
        mock_candidate.industry = "科技"
        mock_candidate.province = "上海"
        mock_candidate.city = "上海"
        mock_candidate.registered_capital = "500万人民币"
        mock_candidate.business_scope = "软件开发"
        mock_candidate.lead_score = 50
        mock_candidate.match_reason = None

        mock_db = MagicMock()

        with patch("app.services.recommendation.SessionLocal", return_value=mock_db), \
             patch.object(service, "_get_won_profiles", return_value=[]), \
             patch.object(service, "_search_by_profile", return_value=[mock_candidate]), \
             patch.object(service, "_get_lead_company_ids", return_value=set()):
            result = await service.recommend_by_profile(
                industry="科技", location="上海", limit=10
            )

        assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_recommend_by_profile_with_capital_range(self, service):
        """带注册资本范围筛选"""
        mock_db = MagicMock()

        with patch("app.services.recommendation.SessionLocal", return_value=mock_db), \
             patch.object(service, "_get_won_profiles", return_value=[]), \
             patch.object(service, "_search_by_profile", return_value=[]), \
             patch.object(service, "_get_lead_company_ids", return_value=set()):
            result = await service.recommend_by_profile(
                industry="科技",
                capital_range=(500, 5000),
                limit=10,
            )

        assert isinstance(result, list)


class TestGetLeadProfile:
    """线索画像分析测试"""

    @pytest.fixture
    def service(self):
        return RecommendationService()

    @pytest.mark.asyncio
    async def test_get_lead_profile_with_data(self, service):
        """有线索数据时返回画像"""
        mock_company = MagicMock()
        mock_company.industry = "科技"
        mock_company.province = "上海"
        mock_company.city = "上海"
        mock_company.registered_capital = "1000万人民币"
        mock_company.business_scope = "软件开发；技术咨询"

        mock_lead = MagicMock()
        mock_lead.stage = "won"
        mock_lead.company = mock_company

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = [mock_lead]

        with patch("app.services.recommendation.SessionLocal", return_value=mock_db):
            result = await service.get_lead_profile()

        assert "industry_distribution" in result
        assert "location_distribution" in result
        assert "capital_range" in result
        assert "common_keywords" in result

    @pytest.mark.asyncio
    async def test_get_lead_profile_no_data(self, service):
        """无线索数据时返回空画像"""
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = []

        with patch("app.services.recommendation.SessionLocal", return_value=mock_db):
            result = await service.get_lead_profile()

        assert result["industry_distribution"] == {}
        assert result["location_distribution"] == {}
        assert result["capital_range"] == {"min": None, "max": None}
        assert result["common_keywords"] == []

    @pytest.mark.asyncio
    async def test_get_lead_profile_industry_distribution(self, service):
        """行业分布统计正确"""
        companies = []
        for industry in ["科技", "科技", "金融", "制造"]:
            c = MagicMock()
            c.industry = industry
            c.province = "上海"
            c.city = "上海"
            c.registered_capital = "1000万人民币"
            c.business_scope = "软件开发"
            companies.append(c)

        leads = []
        for c in companies:
            lead = MagicMock()
            lead.stage = "won"
            lead.company = c
            leads.append(lead)

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = leads

        with patch("app.services.recommendation.SessionLocal", return_value=mock_db):
            result = await service.get_lead_profile()

        assert result["industry_distribution"]["科技"] == 2
        assert result["industry_distribution"]["金融"] == 1
        assert result["industry_distribution"]["制造"] == 1


class TestEdgeCases:
    """边界情况测试"""

    @pytest.fixture
    def service(self):
        return RecommendationService()

    def test_parse_capital_with_wan(self, service):
        """解析'万人民币'格式的注册资本"""
        value = parse_capital("1000万人民币")
        assert value == 1000.0

    def test_parse_capital_with_yi(self, service):
        """解析'亿人民币'格式的注册资本"""
        value = parse_capital("1亿人民币")
        assert value == 10000.0

    def test_parse_capital_with_wan_yuan(self, service):
        """解析'万元'格式的注册资本"""
        value = parse_capital("500万元")
        assert value == 500.0

    def test_parse_capital_unparseable(self, service):
        """无法解析的注册资本返回 0"""
        value = parse_capital("不详")
        assert value == 0.0

    def test_parse_capital_empty(self, service):
        """空字符串注册资本返回 0"""
        value = parse_capital("")
        assert value == 0.0

    def test_parse_capital_none(self, service):
        """None 注册资本返回 0"""
        value = parse_capital(None)
        assert value == 0.0

    def test_extract_scope_keywords(self, service):
        """从经营范围提取关键词"""
        keywords = extract_scope_keywords("软件开发；技术咨询；技术服务；技术开发")
        assert "软件开发" in keywords
        assert "技术咨询" in keywords

    def test_extract_scope_keywords_empty(self, service):
        """空经营范围返回空列表"""
        keywords = extract_scope_keywords("")
        assert keywords == []

    def test_extract_scope_keywords_none(self, service):
        """None 经营范围返回空列表"""
        keywords = extract_scope_keywords(None)
        assert keywords == []

    @pytest.mark.asyncio
    async def test_db_session_closed_on_exception(self, service):
        """数据库异常时会话正确关闭"""
        mock_db = MagicMock()
        mock_db.query.side_effect = Exception("数据库连接失败")

        with patch("app.services.recommendation.SessionLocal", return_value=mock_db):
            result = await service.recommend_similar(company_id=1)

        mock_db.close.assert_called()
        assert result == []
