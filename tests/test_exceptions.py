# tests/test_exceptions.py
import pytest
from app.exceptions import (
    LeadMinerError, PlatformError, ParseError,
    RateLimitError, AuthError, SearchError, ValidationError,
    InputValidationError, NotFoundError, ConflictError,
)


def test_leadminer_error_basic():
    err = LeadMinerError("测试错误", details={"key": "value"})
    assert str(err) == "测试错误"
    assert err.details == {"key": "value"}


def test_leadminer_error_no_details():
    err = LeadMinerError("简单错误")
    assert err.details == {}


def test_leadminer_error_code():
    err = LeadMinerError("测试")
    assert err.error_code == "INTERNAL_ERROR"


def test_leadminer_to_dict():
    err = LeadMinerError("测试错误", details={"field": "name"})
    d = err.to_dict()
    assert d["success"] is False
    assert d["error_code"] == "INTERNAL_ERROR"
    assert d["message"] == "测试错误"
    assert d["details"] == {"field": "name"}


def test_leadminer_to_dict_empty_details():
    err = LeadMinerError("简单错误")
    d = err.to_dict()
    assert d["details"] == {}


def test_platform_error_inherits():
    err = PlatformError("平台挂了")
    assert isinstance(err, LeadMinerError)
    assert err.error_code == "PLATFORM_ERROR"


def test_rate_limit_inherits_platform():
    err = RateLimitError("被封了")
    assert isinstance(err, PlatformError)
    assert isinstance(err, LeadMinerError)
    assert err.error_code == "RATE_LIMIT_ERROR"


def test_auth_error_inherits_platform():
    err = AuthError("key 无效")
    assert isinstance(err, PlatformError)
    assert err.error_code == "AUTH_ERROR"


def test_parse_error_standalone():
    err = ParseError("HTML 解析失败", details={"tag": "div"})
    assert isinstance(err, LeadMinerError)
    assert err.details == {"tag": "div"}
    assert err.error_code == "PARSE_ERROR"


def test_search_error_standalone():
    err = SearchError("搜索超时")
    assert isinstance(err, LeadMinerError)
    assert err.error_code == "SEARCH_ERROR"


def test_validation_error_standalone():
    err = ValidationError("字段缺失", details={"field": "name"})
    assert isinstance(err, LeadMinerError)
    assert err.error_code == "VALIDATION_ERROR"


def test_input_validation_error():
    err = InputValidationError("关键词不合法", details={"keyword": "<script>"})
    assert isinstance(err, LeadMinerError)
    assert err.error_code == "INPUT_VALIDATION_ERROR"
    d = err.to_dict()
    assert d["error_code"] == "INPUT_VALIDATION_ERROR"


def test_not_found_error():
    err = NotFoundError("企业不存在", details={"id": 123})
    assert isinstance(err, LeadMinerError)
    assert err.error_code == "NOT_FOUND_ERROR"
    d = err.to_dict()
    assert d["error_code"] == "NOT_FOUND_ERROR"


def test_conflict_error():
    err = ConflictError("企业已存在", details={"name": "测试公司"})
    assert isinstance(err, LeadMinerError)
    assert err.error_code == "CONFLICT_ERROR"
    d = err.to_dict()
    assert d["error_code"] == "CONFLICT_ERROR"


def test_subclass_to_dict_inherits_error_code():
    err = RateLimitError("频率限制")
    d = err.to_dict()
    assert d["error_code"] == "RATE_LIMIT_ERROR"
    assert d["message"] == "频率限制"
