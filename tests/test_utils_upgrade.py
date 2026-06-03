"""
测试 utils.py 升级模块
覆盖: retry_with_backoff, CircuitBreaker, TTLCache, sanitize_input, mask_sensitive
"""

import time
import threading
from unittest.mock import patch, MagicMock

import pytest

from app.utils import (
    retry_with_backoff,
    CircuitBreaker,
    TTLCache,
    sanitize_input,
    mask_sensitive,
    utcnow,
)
from datetime import datetime, timezone


# ============================================================================
# retry_with_backoff 测试
# ============================================================================


class TestRetryWithBackoff:
    """测试指数退避重试装饰器"""

    def test_success_no_retry(self):
        """成功调用不重试"""
        call_count = 0

        @retry_with_backoff(max_attempts=3, backoff_base=0.01)
        def ok_func():
            nonlocal call_count
            call_count += 1
            return "ok"

        result = ok_func()
        assert result == "ok"
        assert call_count == 1

    def test_retry_then_succeed(self):
        """前几次失败后成功"""
        call_count = 0

        @retry_with_backoff(max_attempts=3, backoff_base=0.01)
        def flaky_func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ConnectionError("连接失败")
            return "ok"

        result = flaky_func()
        assert result == "ok"
        assert call_count == 3

    def test_all_attempts_fail(self):
        """所有重试都失败时抛出最后一个异常"""
        @retry_with_backoff(max_attempts=2, backoff_base=0.01)
        def always_fail():
            raise ValueError("始终失败")

        with pytest.raises(ValueError, match="始终失败"):
            always_fail()

    def test_retryable_exceptions_filter(self):
        """只重试指定类型的异常"""
        call_count = 0

        @retry_with_backoff(
            max_attempts=3,
            backoff_base=0.01,
            retryable_exceptions=(ConnectionError,),
        )
        def mixed_error():
            nonlocal call_count
            call_count += 1
            raise TypeError("不重试的类型")

        with pytest.raises(TypeError, match="不重试的类型"):
            mixed_error()
        assert call_count == 1

    def test_backoff_timing(self):
        """验证退避时间随重试次数指数增长"""
        sleep_times = []

        with patch("app.utils.time.sleep") as mock_sleep:
            @retry_with_backoff(max_attempts=4, backoff_base=2.0)
            def always_fail():
                raise ConnectionError("失败")

            with pytest.raises(ConnectionError):
                always_fail()

            assert mock_sleep.call_count == 3
            mock_sleep.assert_any_call(2.0)
            mock_sleep.assert_any_call(4.0)
            mock_sleep.assert_any_call(8.0)

    def test_default_params_from_settings(self):
        """未指定参数时从配置读取"""
        with patch("app.utils.time.sleep"):
            with patch("app.config.settings") as mock_settings:
                mock_settings.RETRY_MAX_ATTEMPTS = 2
                mock_settings.RETRY_BACKOFF_BASE = 0.01

                call_count = 0

                @retry_with_backoff()
                def fail_func():
                    nonlocal call_count
                    call_count += 1
                    raise RuntimeError("失败")

                with pytest.raises(RuntimeError):
                    fail_func()
                assert call_count == 2

    def test_preserves_function_name(self):
        """装饰器保留原函数名"""
        @retry_with_backoff(max_attempts=1)
        def my_function():
            pass

        assert my_function.__name__ == "my_function"


# ============================================================================
# CircuitBreaker 测试
# ============================================================================


class TestCircuitBreaker:
    """测试熔断器状态转换"""

    def test_initial_state_is_closed(self):
        """初始状态为 CLOSED"""
        cb = CircuitBreaker()
        assert cb.state == CircuitBreaker.CLOSED

    def test_closed_to_open_after_threshold(self):
        """连续失败超过阈值后进入 OPEN 状态"""
        cb = CircuitBreaker(failure_threshold=3)
        for _ in range(3):
            cb.record_failure()
        assert cb.state == CircuitBreaker.OPEN

    def test_open_to_half_open_after_recovery_timeout(self):
        """OPEN 状态超过恢复时间后转为 HALF_OPEN"""
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.01)
        cb.record_failure()
        assert cb.state == CircuitBreaker.OPEN

        time.sleep(0.02)
        assert cb.state == CircuitBreaker.HALF_OPEN

    def test_half_open_to_closed_on_success(self):
        """HALF_OPEN 状态下成功调用恢复为 CLOSED"""
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.01)
        cb.record_failure()
        time.sleep(0.02)
        assert cb.state == CircuitBreaker.HALF_OPEN

        cb.record_success()
        assert cb.state == CircuitBreaker.CLOSED

    def test_half_open_to_open_on_failure(self):
        """HALF_OPEN 状态下失败重新进入 OPEN"""
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.01)
        cb.record_failure()
        time.sleep(0.02)
        assert cb.state == CircuitBreaker.HALF_OPEN

        cb.record_failure()
        assert cb.state == CircuitBreaker.OPEN

    def test_success_resets_failure_count(self):
        """成功调用重置失败计数"""
        cb = CircuitBreaker(failure_threshold=3)
        cb.record_failure()
        cb.record_failure()
        cb.record_success()
        assert cb._failure_count == 0
        assert cb.state == CircuitBreaker.CLOSED

    def test_decorator_blocks_when_open(self):
        """OPEN 状态下装饰器直接抛出 RuntimeError"""
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=60.0)

        @cb
        def failing_func():
            raise Exception("服务不可用")

        with pytest.raises(Exception):
            failing_func()

        with pytest.raises(RuntimeError, match="熔断器已开启"):
            failing_func()

    def test_decorator_passes_through_on_success(self):
        """CLOSED 状态下装饰器正常传递结果"""
        cb = CircuitBreaker(failure_threshold=3)

        @cb
        def ok_func():
            return "success"

        assert ok_func() == "success"
        assert cb.state == CircuitBreaker.CLOSED

    def test_decorator_records_failure_on_exception(self):
        """装饰器捕获指定异常并记录失败"""
        cb = CircuitBreaker(failure_threshold=2, exception_type=ValueError)

        @cb
        def value_error_func():
            raise ValueError("值错误")

        with pytest.raises(ValueError):
            value_error_func()
        assert cb._failure_count == 1

    def test_decorator_ignores_non_matching_exception(self):
        """非匹配异常类型不触发熔断记录"""
        cb = CircuitBreaker(failure_threshold=2, exception_type=ValueError)

        @cb
        def type_error_func():
            raise TypeError("类型错误")

        with pytest.raises(TypeError):
            type_error_func()
        assert cb._failure_count == 0

    def test_decorator_half_open_success_recovers(self):
        """HALF_OPEN 状态下成功调用恢复 CLOSED"""
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.01)

        @cb
        def fail_once():
            raise Exception("临时故障")

        with pytest.raises(Exception):
            fail_once()

        time.sleep(0.02)

        @cb
        def recover():
            return "recovered"

        assert recover() == "recovered"
        assert cb.state == CircuitBreaker.CLOSED

    def test_thread_safety(self):
        """多线程并发操作熔断器不会崩溃"""
        cb = CircuitBreaker(failure_threshold=100)
        errors = []

        def worker():
            try:
                for _ in range(50):
                    cb.record_failure()
                    cb.state
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0


# ============================================================================
# TTLCache 测试
# ============================================================================


class TestTTLCache:
    """测试线程安全 TTL 缓存"""

    def test_set_and_get(self):
        """基本存取"""
        cache = TTLCache(ttl=60)
        cache.set("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_get_missing_key_returns_default(self):
        """获取不存在的键返回默认值"""
        cache = TTLCache(ttl=60)
        assert cache.get("missing") is None
        assert cache.get("missing", "fallback") == "fallback"

    def test_expired_item_returns_default(self):
        """过期项返回默认值"""
        cache = TTLCache(ttl=0.01)
        cache.set("key1", "value1")
        time.sleep(0.02)
        assert cache.get("key1") is None

    def test_delete_existing_key(self):
        """删除存在的键返回 True"""
        cache = TTLCache(ttl=60)
        cache.set("key1", "value1")
        assert cache.delete("key1") is True
        assert cache.get("key1") is None

    def test_delete_missing_key(self):
        """删除不存在的键返回 False"""
        cache = TTLCache(ttl=60)
        assert cache.delete("nonexistent") is False

    def test_clear(self):
        """清空缓存"""
        cache = TTLCache(ttl=60)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.clear()
        assert cache.size == 0
        assert cache.get("a") is None

    def test_cleanup_removes_expired(self):
        """cleanup 清理过期项并返回数量"""
        cache = TTLCache(ttl=0.01)
        cache.set("expired1", "v1")
        cache.set("expired2", "v2")
        cache.set("fresh", "v3", ttl=60)
        time.sleep(0.02)
        removed = cache.cleanup()
        assert removed == 2
        assert cache.get("fresh") == "v3"
        assert cache.get("expired1") is None

    def test_cleanup_no_expired(self):
        """没有过期项时 cleanup 返回 0"""
        cache = TTLCache(ttl=60)
        cache.set("key1", "value1")
        assert cache.cleanup() == 0

    def test_size_property(self):
        """size 属性返回当前缓存项数量"""
        cache = TTLCache(ttl=60)
        assert cache.size == 0
        cache.set("a", 1)
        cache.set("b", 2)
        assert cache.size == 2

    def test_custom_ttl_per_item(self):
        """单独设置某项的 TTL"""
        cache = TTLCache(ttl=60)
        cache.set("short", "value", ttl=0.01)
        cache.set("long", "value", ttl=60)
        time.sleep(0.02)
        assert cache.get("short") is None
        assert cache.get("long") == "value"

    def test_default_ttl_from_settings(self):
        """未指定 TTL 时从配置读取"""
        with patch("app.config.settings") as mock_settings:
            mock_settings.CACHE_TTL = 42
            cache = TTLCache()
            assert cache._ttl == 42

    def test_overwrite_existing_key(self):
        """覆盖已存在的键"""
        cache = TTLCache(ttl=60)
        cache.set("key1", "old")
        cache.set("key1", "new")
        assert cache.get("key1") == "new"

    def test_thread_safety(self):
        """多线程并发读写不崩溃"""
        cache = TTLCache(ttl=60)
        errors = []

        def writer(n):
            try:
                for i in range(50):
                    cache.set(f"key_{n}_{i}", i)
            except Exception as e:
                errors.append(e)

        def reader():
            try:
                for i in range(50):
                    cache.get(f"key_0_{i}")
            except Exception as e:
                errors.append(e)

        threads = [
            threading.Thread(target=writer, args=(n,)) for n in range(2)
        ] + [threading.Thread(target=reader) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0


# ============================================================================
# sanitize_input 测试
# ============================================================================


class TestSanitizeInput:
    """测试 XSS 防护输入清理"""

    def test_removes_script_tag(self):
        """移除 script 标签"""
        result = sanitize_input('<script>alert("xss")</script>hello')
        assert "<script>" not in result
        assert "hello" in result

    def test_removes_iframe_tag(self):
        """移除 iframe 标签"""
        result = sanitize_input('<iframe src="evil.com"></iframe>content')
        assert "<iframe" not in result
        assert "content" in result

    def test_removes_event_handlers(self):
        """移除事件处理器属性"""
        result = sanitize_input('<div onclick="evil()">text</div>')
        assert "onclick" not in result

    def test_removes_javascript_href(self):
        """移除 javascript: 协议链接"""
        result = sanitize_input('<a href="javascript:alert(1)">link</a>')
        assert "javascript:" not in result

    def test_escapes_html_entities(self):
        """转义 HTML 特殊字符"""
        result = sanitize_input('<b>bold</b>')
        assert "&lt;b&gt;" in result

    def test_strips_whitespace(self):
        """去除首尾空白"""
        result = sanitize_input("  hello  ")
        assert result == "hello"

    def test_plain_text_unchanged(self):
        """纯文本不做有害修改"""
        result = sanitize_input("Hello World 123")
        assert result == "Hello World 123"

    def test_removes_multiple_dangerous_tags(self):
        """同时移除多种危险标签"""
        html_input = '<script>x</script><iframe>y</iframe><object>z</object>safe'
        result = sanitize_input(html_input)
        assert "<script>" not in result
        assert "<iframe" not in result
        assert "<object" not in result
        assert "safe" in result

    def test_removes_form_elements(self):
        """移除表单元素"""
        result = sanitize_input('<form action="/evil"><input type="text"></form>data')
        assert "<form" not in result
        assert "<input" not in result

    def test_removes_onerror_handler(self):
        """移除 onerror 事件处理器"""
        result = sanitize_input('<img src=x onerror="alert(1)">')
        assert "onerror" not in result

    def test_empty_string(self):
        """空字符串输入"""
        assert sanitize_input("") == ""


# ============================================================================
# mask_sensitive 测试
# ============================================================================


class TestMaskSensitive:
    """测试敏感信息脱敏"""

    def test_phone_explicit(self):
        """显式指定手机号脱敏"""
        assert mask_sensitive("13812345678", kind="phone") == "138****5678"

    def test_phone_auto_detect(self):
        """自动检测手机号"""
        assert mask_sensitive("13812345678") == "138****5678"

    def test_email_explicit(self):
        """显式指定邮箱脱敏"""
        result = mask_sensitive("user@example.com", kind="email")
        assert result.startswith("us")
        assert result.endswith("@example.com")
        assert "***" in result

    def test_email_auto_detect(self):
        """自动检测邮箱"""
        result = mask_sensitive("admin@test.org")
        assert "@" in result
        assert "admin" not in result or result.startswith("a")

    def test_id_card_explicit(self):
        """显式指定身份证脱敏"""
        result = mask_sensitive("110101199001011234", kind="id_card")
        assert result.startswith("110")
        assert result.endswith("1234")
        assert "***********" in result

    def test_id_card_auto_detect(self):
        """自动检测身份证号（18位数字）"""
        result = mask_sensitive("110101199001011234")
        assert result.startswith("110")
        assert result.endswith("1234")

    def test_short_string_no_mask(self):
        """2字符及以下不脱敏"""
        assert mask_sensitive("ab") == "ab"
        assert mask_sensitive("a") == "a"

    def test_generic_masking(self):
        """无法识别类型时的通用脱敏"""
        result = mask_sensitive("abcdefghij")
        assert "*" in result
        assert result[0] == "a"
        assert result[-1] == "j"

    def test_phone_wrong_length_not_matched(self):
        """非11位数字不匹配手机号模式"""
        result = mask_sensitive("1381234567")
        assert result != "138****4567"

    def test_email_short_local_part(self):
        """邮箱本地部分很短时的脱敏"""
        result = mask_sensitive("a@b.com", kind="email")
        assert "@" in result
