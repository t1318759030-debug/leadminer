"""
行业提示词模板测试
"""
import pytest
from app.llm.industry_prompts import (
    detect_industry, get_industry_prompt, get_industry_temperature,
    INDUSTRY_PROMPTS, INDUSTRY_KEYWORDS,
)


class TestDetectIndustry:
    def test_tech(self):
        assert detect_industry(["软件开发", "AI"]) == "tech"

    def test_finance(self):
        assert detect_industry(["投资基金"]) == "finance"

    def test_medical(self):
        assert detect_industry(["医疗器械公司"]) == "medical"

    def test_manufacturing(self):
        assert detect_industry(["机械制造"]) == "manufacturing"

    def test_education(self):
        assert detect_industry(["教育培训"]) == "education"

    def test_unknown(self):
        assert detect_industry(["餐饮管理"]) is None

    def test_empty(self):
        assert detect_industry([]) is None


class TestGetIndustryPrompt:
    def test_tech_search_prompt(self):
        prompt = get_industry_prompt("tech", "company_search")
        assert prompt is not None
        assert "{{ keywords }}" in prompt

    def test_finance_search_prompt(self):
        prompt = get_industry_prompt("finance", "company_search")
        assert prompt is not None
        assert "金融" in prompt

    def test_unknown_industry(self):
        assert get_industry_prompt("unknown", "company_search") is None

    def test_unknown_template(self):
        assert get_industry_prompt("tech", "unknown_template") is None


class TestGetIndustryTemperature:
    def test_finance_temperature(self):
        assert get_industry_temperature("finance") == 0.1

    def test_tech_temperature(self):
        assert get_industry_temperature("tech") == 0.2

    def test_medical_temperature(self):
        assert get_industry_temperature("medical") == 0.1

    def test_default_temperature(self):
        assert get_industry_temperature("unknown") == 0.3


class TestIndustryData:
    def test_all_industries_have_search_template(self):
        for industry in INDUSTRY_PROMPTS:
            assert "company_search" in INDUSTRY_PROMPTS[industry]

    def test_all_industries_have_temperature(self):
        for industry in INDUSTRY_PROMPTS:
            assert "temperature" in INDUSTRY_PROMPTS[industry]

    def test_industry_keywords_coverage(self):
        for industry in INDUSTRY_KEYWORDS:
            assert len(INDUSTRY_KEYWORDS[industry]) > 0
