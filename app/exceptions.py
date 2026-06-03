# app/exceptions.py
"""
自定义异常层次结构
统一错误处理，各层抛出自定义异常而非裸 Exception
"""


class LeadMinerError(Exception):
    """所有自定义异常的基类"""

    error_code: str = "INTERNAL_ERROR"

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict:
        """将异常转换为字典，方便 API 返回"""
        return {
            "success": False,
            "error_code": self.error_code,
            "message": self.message,
            "details": self.details,
        }


class PlatformError(LeadMinerError):
    """平台适配器级别错误（网络失败、反爬、认证失败）"""

    error_code: str = "PLATFORM_ERROR"


class ParseError(LeadMinerError):
    """解析失败（HTML 结构变化、字段提取失败）"""

    error_code: str = "PARSE_ERROR"


class RateLimitError(PlatformError):
    """请求频率限制"""

    error_code: str = "RATE_LIMIT_ERROR"


class AuthError(PlatformError):
    """认证失败（API Key 无效、过期）"""

    error_code: str = "AUTH_ERROR"


class SearchError(LeadMinerError):
    """搜索服务级别错误"""

    error_code: str = "SEARCH_ERROR"


class ValidationError(LeadMinerError):
    """数据验证失败"""

    error_code: str = "VALIDATION_ERROR"


class InputValidationError(LeadMinerError):
    """输入验证失败（用户提交的参数不合法）"""

    error_code: str = "INPUT_VALIDATION_ERROR"


class NotFoundError(LeadMinerError):
    """资源不存在"""

    error_code: str = "NOT_FOUND_ERROR"


class ConflictError(LeadMinerError):
    """资源冲突（如重复创建）"""

    error_code: str = "CONFLICT_ERROR"
