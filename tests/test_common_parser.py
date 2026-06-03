import pytest
from app.adapters.parsers.common_parser import (
    extract_phone, extract_email, extract_address,
    extract_legal_person, extract_capital, extract_date,
    extract_status, extract_company_names,
)


class TestExtractPhone:
    def test_mobile_phone(self):
        assert extract_phone("联系电话：13812345678") == "13812345678"

    def test_landline(self):
        result = extract_phone("电话：021-12345678")
        assert result == "021-12345678"

    def test_landline_no_dash(self):
        result = extract_phone("电话 02112345678")
        assert result == "02112345678"

    def test_no_phone(self):
        assert extract_phone("没有电话的文本") == ""

    def test_mobile_priority_over_landline(self):
        text = "手机13812345678 座机021-12345678"
        assert extract_phone(text) == "13812345678"


class TestExtractEmail:
    def test_valid_email(self):
        assert extract_email("邮箱：test@example.com") == "test@example.com"

    def test_email_with_plus(self):
        assert extract_email("contact+test@domain.org") == "contact+test@domain.org"

    def test_no_email(self):
        assert extract_email("没有邮箱的文本") == ""


class TestExtractAddress:
    def test_address_with_keyword(self):
        result = extract_address("地址：北京市朝阳区建国路88号")
        assert "北京市朝阳区建国路88号" == result

    def test_address_with_province(self):
        result = extract_address("上海市浦东新区陆家嘴环路100号")
        assert result == "上海市浦东新区陆家嘴环路100号"

    def test_address_excludes_company(self):
        result = extract_address("地址：北京市朝阳区某某有限公司")
        assert result == ""

    def test_no_address(self):
        assert extract_address("没有地址的文本") == ""


class TestExtractLegalPerson:
    def test_valid_legal_person(self):
        assert extract_legal_person("法定代表人：张三") == "张三"

    def test_with_colon_variant(self):
        assert extract_legal_person("法定代表人:李四") == "李四"

    def test_no_legal_person(self):
        assert extract_legal_person("没有法人的文本") == ""


class TestExtractCapital:
    def test_valid_capital(self):
        assert extract_capital("注册资本：100万元") == "100万元"

    def test_capital_no_wan(self):
        assert extract_capital("注册资本：5000元") == "5000元"

    def test_no_capital(self):
        assert extract_capital("没有资本的文本") == ""


class TestExtractDate:
    def test_date_with_label(self):
        assert extract_date("成立日期：2020-01-15") == "2020-01-15"

    def test_date_bare(self):
        assert extract_date("2021-06-30 开业") == "2021-06-30"

    def test_no_date(self):
        assert extract_date("没有日期的文本") == ""


class TestExtractStatus:
    @pytest.mark.parametrize("status", ["存续", "在业", "注销", "吊销", "迁出"])
    def test_all_statuses(self, status):
        assert extract_status(f"公司状态：{status}") == status

    def test_no_status(self):
        assert extract_status("没有状态的文本") == ""


class TestExtractCompanyNames:
    def test_valid_names(self):
        text = "上海科技有限公司和北京集团股份有限公司"
        names = extract_company_names(text)
        assert len(names) == 2
        assert "上海科技有限公司" in names
        assert "北京集团股份有限公司" in names

    def test_skips_search_engines(self):
        text = "天眼查企查查爱企查搜索引擎"
        assert extract_company_names(text) == []

    def test_dedup(self):
        text = "上海科技有限公司上海科技有限公司"
        assert len(extract_company_names(text)) == 1

    def test_min_length(self):
        assert extract_company_names("小公司有限公司") == []
