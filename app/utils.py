"""
通用工具函数
提供重试、熔断、缓存、输入清理、脱敏等工业级工具
"""

import html
import re
import time
import threading
import functools
from datetime import datetime, timezone
from typing import Any, Callable, TypeVar, ParamSpec

P = ParamSpec("P")
T = TypeVar("T")


def utcnow() -> datetime:
    """获取当前 UTC 时间（兼容 Python 3.12+ 弃用的 datetime.utcnow()）"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def retry_with_backoff(
    max_attempts: int | None = None,
    backoff_base: float | None = None,
    retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
) -> Callable[[Callable[P, T]], Callable[P, T]]:
    """指数退避重试装饰器

    每次失败后等待 backoff_base * 2^attempt 秒再重试。

    Args:
        max_attempts: 最大重试次数，None 则从配置读取
        backoff_base: 退避基数（秒），None 则从配置读取
        retryable_exceptions: 可重试的异常类型元组

    Returns:
        装饰后的函数

    用法:
        @retry_with_backoff(max_attempts=3, backoff_base=2.0)
        def call_api():
            ...
    """
    def decorator(func: Callable[P, T]) -> Callable[P, T]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            from app.config import settings
            attempts = max_attempts if max_attempts is not None else settings.RETRY_MAX_ATTEMPTS
            base = backoff_base if backoff_base is not None else settings.RETRY_BACKOFF_BASE

            last_exception: Exception | None = None
            for attempt in range(attempts):
                try:
                    return func(*args, **kwargs)
                except retryable_exceptions as e:
                    last_exception = e
                    if attempt < attempts - 1:
                        wait_time = base * (2 ** attempt)
                        time.sleep(wait_time)
            raise last_exception  # type: ignore[misc]
        return wrapper
    return decorator


class CircuitBreaker:
    """熔断器

    连续失败超过 failure_threshold 次后进入 OPEN 状态（熔断），
    等待 recovery_timeout 秒后进入 HALF_OPEN 状态（半开），
    半开状态下一次调用成功则恢复 CLOSED，失败则重新熔断。

    States:
        CLOSED: 正常工作
        OPEN: 熔断中，所有调用直接抛出异常
        HALF_OPEN: 半开，允许一次试探调用
    """

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 60.0,
        exception_type: type[Exception] = Exception,
    ) -> None:
        """初始化熔断器

        Args:
            failure_threshold: 连续失败次数阈值，超过后熔断
            recovery_timeout: 熔断恢复等待时间（秒）
            exception_type: 触发熔断的异常类型
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.exception_type = exception_type
        self._state = self.CLOSED
        self._failure_count = 0
        self._last_failure_time: float = 0.0
        self._lock = threading.Lock()

    @property
    def state(self) -> str:
        """当前熔断器状态"""
        with self._lock:
            if self._state == self.OPEN:
                if time.monotonic() - self._last_failure_time >= self.recovery_timeout:
                    self._state = self.HALF_OPEN
            return self._state

    def record_success(self) -> None:
        """记录一次成功调用"""
        with self._lock:
            self._failure_count = 0
            self._state = self.CLOSED

    def record_failure(self) -> None:
        """记录一次失败调用"""
        with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.monotonic()
            if self._failure_count >= self.failure_threshold:
                self._state = self.OPEN

    def __call__(self, func: Callable[P, T]) -> Callable[P, T]:
        """作为装饰器使用

        用法:
            breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=30)

            @breaker
            def call_external_api():
                ...
        """
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            current_state = self.state
            if current_state == self.OPEN:
                raise RuntimeError(
                    f"熔断器已开启，服务不可用（已连续失败 {self._failure_count} 次，"
                    f"将在 {self.recovery_timeout} 秒后半开尝试）"
                )
            try:
                result = func(*args, **kwargs)
                self.record_success()
                return result
            except self.exception_type:
                self.record_failure()
                raise
        return wrapper


class TTLCache:
    """线程安全的 TTL 缓存

    每个缓存项在 ttl 秒后自动过期。支持 get、set、delete 操作。

    用法:
        cache = TTLCache(ttl=300)
        cache.set("key", "value")
        result = cache.get("key")
    """

    def __init__(self, ttl: int | None = None) -> None:
        """初始化 TTL 缓存

        Args:
            ttl: 缓存过期时间（秒），None 则从配置读取
        """
        from app.config import settings
        self._ttl = ttl if ttl is not None else settings.CACHE_TTL
        self._store: dict[str, tuple[Any, float]] = {}
        self._lock = threading.Lock()

    def get(self, key: str, default: Any = None) -> Any:
        """获取缓存值

        Args:
            key: 缓存键
            default: 键不存在或已过期时的默认返回值

        Returns:
            缓存值，不存在或过期则返回 default
        """
        with self._lock:
            if key not in self._store:
                return default
            value, expire_at = self._store[key]
            if time.monotonic() > expire_at:
                del self._store[key]
                return default
            return value

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        """设置缓存值

        Args:
            key: 缓存键
            value: 缓存值
            ttl: 可选的单独过期时间（秒），None 则使用全局 TTL
        """
        effective_ttl = ttl if ttl is not None else self._ttl
        with self._lock:
            self._store[key] = (value, time.monotonic() + effective_ttl)

    def delete(self, key: str) -> bool:
        """删除缓存项

        Args:
            key: 缓存键

        Returns:
            是否成功删除（键存在则 True）
        """
        with self._lock:
            if key in self._store:
                del self._store[key]
                return True
            return False

    def clear(self) -> None:
        """清空所有缓存"""
        with self._lock:
            self._store.clear()

    def cleanup(self) -> int:
        """清理所有过期缓存项

        Returns:
            清理的过期项数量
        """
        now = time.monotonic()
        with self._lock:
            expired_keys = [k for k, (_, expire_at) in self._store.items() if now > expire_at]
            for k in expired_keys:
                del self._store[k]
            return len(expired_keys)

    @property
    def size(self) -> int:
        """当前缓存项数量（含可能过期的）"""
        with self._lock:
            return len(self._store)


_DANGEROUS_TAGS = re.compile(
    r"<\s*/?(script|iframe|object|embed|form|input|textarea|select|button|link|meta|base)[^>]*>",
    re.IGNORECASE,
)

_EVENT_HANDLERS = re.compile(
    r'\s+on\w+\s*=\s*["\'][^"\']*["\']',
    re.IGNORECASE,
)

_JAVASCRIPT_HREF = re.compile(
    r'href\s*=\s*["\']javascript:[^"\']*["\']',
    re.IGNORECASE,
)


def sanitize_input(value: str) -> str:
    """清理用户输入，防止 XSS 攻击

    处理步骤：
    1. 移除危险 HTML 标签（script、iframe、object 等）
    2. 移除事件处理器属性（onclick、onerror 等）
    3. 移除 javascript: 协议链接
    4. 转义剩余 HTML 特殊字符

    Args:
        value: 原始用户输入

    Returns:
        清理后的安全字符串
    """
    cleaned = _DANGEROUS_TAGS.sub("", value)
    cleaned = _EVENT_HANDLERS.sub("", cleaned)
    cleaned = _JAVASCRIPT_HREF.sub("", cleaned)
    cleaned = html.escape(cleaned, quote=True)
    return cleaned.strip()


_PHONE_PATTERN = re.compile(r"(\d{3})\d{4}(\d{4})")
_EMAIL_PATTERN = re.compile(r"(.{1,2})(.*)(@.*)")
_ID_CARD_PATTERN = re.compile(r"(\d{3})\d{10}(\d{4})")


def mask_sensitive(value: str, kind: str = "auto") -> str:
    """对敏感信息进行脱敏处理

    支持手机号、邮箱、身份证号的脱敏。

    Args:
        value: 原始敏感信息
        kind: 类型提示，可选 "phone"、"email"、"id_card"、"auto"（自动检测）

    Returns:
        脱敏后的字符串

    示例:
        mask_sensitive("13812345678")       -> "138****5678"
        mask_sensitive("user@example.com")  -> "us***@example.com"
        mask_sensitive("110101199001011234") -> "110***********1234"
    """
    if kind == "phone" or (kind == "auto" and _PHONE_PATTERN.match(value) and len(value) == 11):
        return _PHONE_PATTERN.sub(r"\1****\2", value)
    if kind == "email" or (kind == "auto" and "@" in value):
        return _EMAIL_PATTERN.sub(lambda m: f"{m.group(1)}{'*' * max(len(m.group(2)), 3)}{m.group(3)}", value)
    if kind == "id_card" or (kind == "auto" and len(value) == 18 and value[:17].isdigit()):
        return _ID_CARD_PATTERN.sub(r"\1***********\2", value)
    if len(value) <= 2:
        return value
    visible = max(len(value) // 4, 1)
    return value[:visible] + "*" * (len(value) - visible * 2) + value[-visible:]
