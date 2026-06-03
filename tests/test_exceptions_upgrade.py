"""
测试 exceptions.py 升级模块
覆盖: InputValidationError, NotFoundError, ConflictError, LeadMinerError.to_dict
"""

import pytest

from app.exceptions import (
    LeadMinerError,
    PlatformError,
    ParseError,
    RateLimitError,
    AuthError,
    SearchError,
    ValidationError,
    InputValidationError,
    NotFoundError,
    ConflictError,
)


# ============================================================================
# InputValidationError 测试
# ============================================================================


class TestInputValidationError:
    """测试输入验证异常"""

    def test_error_code(self):
        """error_code 为 INPUT_VALIDATION_ERROR"""
        err = InputValidationError("关键词不合法")
        assert err.error_code == "INPUT_VALIDATION_ERROR"

    def test_inherits_leadminer_error(self):
        """继承自 LeadMinerError"""
        err = InputValidationError("参数错误")
        assert isinstance(err, LeadMinerError)

    def test_to_dict(self):
        """to_dict 包含正确的 error_code"""
        err = InputValidationError("关键词不合法", details={"keyword": "<script>"})
        d = err.to_dict()
        assert d["success"] is False
        assert d["error_code"] == "INPUT_VALIDATION_ERROR"
        assert d["message"] == "关键词不合法"
        assert d["details"] == {"keyword": "<script>"}

    def test_to_dict_without_details(self):
        """无 details 时 to_dict 返回空字典"""
        err = InputValidationError("简单错误")
        d = err.to_dict()
        assert d["details"] == {}

    def test_str_representation(self):
        """字符串表示为错误消息"""
        err = InputValidationError("输入非法")
        assert str(err) == "输入非法"

    def test_can_be_caught_as_base(self):
        """可以被 LeadMinerError 捕获"""
        with pytest.raises(LeadMinerError):
            raise InputValidationError("测试")


# ============================================================================
# NotFoundError 测试
# ============================================================================


class TestNotFoundError:
    """测试资源不存在异常"""

    def test_error_code(self):
        """error_code 为 NOT_FOUND_ERROR"""
        err = NotFoundError("企业不存在")
        assert err.error_code == "NOT_FOUND_ERROR"

    def test_inherits_leadminer_error(self):
        """继承自 LeadMinerError"""
        err = NotFoundError("未找到")
        assert isinstance(err, LeadMinerError)

    def test_to_dict(self):
        """to_dict 包含正确的 error_code"""
        err = NotFoundError("企业不存在", details={"id": 123})
        d = err.to_dict()
        assert d["success"] is False
        assert d["error_code"] == "NOT_FOUND_ERROR"
        assert d["message"] == "企业不存在"
        assert d["details"] == {"id": 123}

    def test_to_dict_without_details(self):
        """无 details 时 to_dict 返回空字典"""
        err = NotFoundError("简单错误")
        d = err.to_dict()
        assert d["details"] == {}

    def test_str_representation(self):
        """字符串表示为错误消息"""
        err = NotFoundError("资源缺失")
        assert str(err) == "资源缺失"

    def test_can_be_caught_as_base(self):
        """可以被 LeadMinerError 捕获"""
        with pytest.raises(LeadMinerError):
            raise NotFoundError("测试")


# ============================================================================
# ConflictError 测试
# ============================================================================


class TestConflictError:
    """测试资源冲突异常"""

    def test_error_code(self):
        """error_code 为 CONFLICT_ERROR"""
        err = ConflictError("企业已存在")
        assert err.error_code == "CONFLICT_ERROR"

    def test_inherits_leadminer_error(self):
        """继承自 LeadMinerError"""
        err = ConflictError("冲突")
        assert isinstance(err, LeadMinerError)

    def test_to_dict(self):
        """to_dict 包含正确的 error_code"""
        err = ConflictError("企业已存在", details={"name": "测试公司"})
        d = err.to_dict()
        assert d["success"] is False
        assert d["error_code"] == "CONFLICT_ERROR"
        assert d["message"] == "企业已存在"
        assert d["details"] == {"name": "测试公司"}

    def test_to_dict_without_details(self):
        """无 details 时 to_dict 返回空字典"""
        err = ConflictError("简单冲突")
        d = err.to_dict()
        assert d["details"] == {}

    def test_str_representation(self):
        """字符串表示为错误消息"""
        err = ConflictError("重复创建")
        assert str(err) == "重复创建"

    def test_can_be_caught_as_base(self):
        """可以被 LeadMinerError 捕获"""
        with pytest.raises(LeadMinerError):
            raise ConflictError("测试")


# ============================================================================
# LeadMinerError.to_dict 格式验证
# ============================================================================


class TestLeadMinerErrorToDict:
    """测试基类 to_dict 格式"""

    def test_to_dict_keys(self):
        """to_dict 包含所有必需的键"""
        err = LeadMinerError("测试")
        d = err.to_dict()
        assert set(d.keys()) == {"success", "error_code", "message", "details"}

    def test_to_dict_success_always_false(self):
        """success 字段始终为 False"""
        err = LeadMinerError("测试")
        assert err.to_dict()["success"] is False

    def test_to_dict_with_complex_details(self):
        """details 支持复杂嵌套结构"""
        details = {
            "fields": ["name", "email"],
            "errors": [{"field": "name", "msg": "必填"}],
        }
        err = LeadMinerError("验证失败", details=details)
        d = err.to_dict()
        assert d["details"]["fields"] == ["name", "email"]
        assert len(d["details"]["errors"]) == 1

    def test_subclass_to_dict_preserves_error_code(self):
        """子类 to_dict 保留各自的 error_code"""
        test_cases = [
            (InputValidationError("a"), "INPUT_VALIDATION_ERROR"),
            (NotFoundError("a"), "NOT_FOUND_ERROR"),
            (ConflictError("a"), "CONFLICT_ERROR"),
            (PlatformError("a"), "PLATFORM_ERROR"),
            (ParseError("a"), "PARSE_ERROR"),
            (RateLimitError("a"), "RATE_LIMIT_ERROR"),
            (AuthError("a"), "AUTH_ERROR"),
            (SearchError("a"), "SEARCH_ERROR"),
            (ValidationError("a"), "VALIDATION_ERROR"),
        ]
        for err, expected_code in test_cases:
            assert err.to_dict()["error_code"] == expected_code

    def test_exception_hierarchy(self):
        """验证异常继承关系"""
        assert issubclass(InputValidationError, LeadMinerError)
        assert issubclass(NotFoundError, LeadMinerError)
        assert issubclass(ConflictError, LeadMinerError)
        assert issubclass(PlatformError, LeadMinerError)
        assert issubclass(RateLimitError, PlatformError)
        assert issubclass(AuthError, PlatformError)
        assert issubclass(ParseError, LeadMinerError)
        assert issubclass(SearchError, LeadMinerError)
        assert issubclass(ValidationError, LeadMinerError)
