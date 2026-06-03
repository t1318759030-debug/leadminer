"""
测试工具执行引擎模块
测试: ToolExecutor
"""

import pytest
from unittest.mock import AsyncMock, patch
from app.tools.base import BaseTool, ToolResult, ToolType
from app.tools.registry import ToolRegistry
from app.tools.executor import ToolExecutor, MAX_RESULT_LENGTH


class MockSuccessTool(BaseTool):
    """模拟成功工具"""
    name = "success_tool"
    description = "成功工具"
    tool_type = ToolType.ENVIRONMENT

    async def execute(self, **kwargs):
        return ToolResult(success=True, data=kwargs)


class MockFailingTool(BaseTool):
    """模拟失败工具"""
    name = "failing_tool"
    description = "失败工具"
    tool_type = ToolType.ENVIRONMENT

    async def execute(self, **kwargs):
        raise RuntimeError("模拟执行失败")


class MockLargeResultTool(BaseTool):
    """模拟大结果工具"""
    name = "large_result_tool"
    description = "大结果工具"
    tool_type = ToolType.ENVIRONMENT

    async def execute(self, **kwargs):
        return ToolResult(success=True, data="x" * (MAX_RESULT_LENGTH + 1000))


class MockEmptyToolNameTool(BaseTool):
    """模拟不填充 tool_name 的工具"""
    name = "empty_name_tool"
    description = "空名称工具"
    tool_type = ToolType.ENVIRONMENT

    async def execute(self, **kwargs):
        return ToolResult(success=True, data="test")


# ============================================================================
# ToolExecutor 初始化测试
# ============================================================================

class TestToolExecutorInit:
    """测试执行器初始化"""

    def test_init_with_registry(self):
        """测试使用注册表初始化"""
        registry = ToolRegistry()
        executor = ToolExecutor(registry)
        assert executor._registry is registry

    def test_init_with_none_registry(self):
        """测试传入空注册表"""
        executor = ToolExecutor(None)
        assert executor._registry is None


# ============================================================================
# 执行测试 - 成功场景
# ============================================================================

class TestToolExecutorExecute:
    """测试工具执行"""

    @pytest.mark.asyncio
    async def test_execute_success(self):
        """测试成功执行工具"""
        registry = ToolRegistry()
        registry.register(MockSuccessTool())
        executor = ToolExecutor(registry)

        result = await executor.execute("success_tool", query="test")
        assert result.success is True
        assert result.data == {"query": "test"}
        assert result.tool_name == "success_tool"

    @pytest.mark.asyncio
    async def test_execute_success_with_multiple_params(self):
        """测试执行工具带多个参数"""
        registry = ToolRegistry()
        registry.register(MockSuccessTool())
        executor = ToolExecutor(registry)

        result = await executor.execute(
            "success_tool",
            query="test",
            num=42,
            flag=True,
        )
        assert result.success is True
        assert result.data["query"] == "test"
        assert result.data["num"] == 42
        assert result.data["flag"] is True

    @pytest.mark.asyncio
    async def test_execute_fills_tool_name(self):
        """测试执行器自动填充 tool_name"""
        registry = ToolRegistry()
        registry.register(MockEmptyToolNameTool())
        executor = ToolExecutor(registry)

        result = await executor.execute("empty_name_tool")
        assert result.tool_name == "empty_name_tool"


# ============================================================================
# 执行测试 - 失败场景
# ============================================================================

class TestToolExecutorErrors:
    """测试执行错误场景"""

    @pytest.mark.asyncio
    async def test_execute_tool_not_found(self):
        """测试工具未找到"""
        registry = ToolRegistry()
        executor = ToolExecutor(registry)

        result = await executor.execute("nonexistent_tool")
        assert result.success is False
        assert "工具未找到" in result.error
        assert "nonexistent_tool" in result.error
        assert "可用工具" in result.error

    @pytest.mark.asyncio
    async def test_execute_tool_not_found_shows_available(self):
        """测试工具未找到时显示可用工具列表"""
        registry = ToolRegistry()
        registry.register(MockSuccessTool())
        executor = ToolExecutor(registry)

        result = await executor.execute("nonexistent")
        assert result.success is False
        assert "success_tool" in result.error

    @pytest.mark.asyncio
    async def test_execute_tool_raises_exception(self):
        """测试工具执行抛出异常"""
        registry = ToolRegistry()
        registry.register(MockFailingTool())
        executor = ToolExecutor(registry)

        result = await executor.execute("failing_tool")
        assert result.success is False
        assert "模拟执行失败" in result.error
        assert result.tool_name == "failing_tool"

    @pytest.mark.asyncio
    async def test_execute_logs_error(self):
        """测试执行失败时记录日志"""
        registry = ToolRegistry()
        registry.register(MockFailingTool())
        executor = ToolExecutor(registry)

        with patch("app.tools.executor.logger") as mock_logger:
            await executor.execute("failing_tool")
            mock_logger.error.assert_called_once()


# ============================================================================
# 结果截断测试
# ============================================================================

class TestToolExecutorTruncate:
    """测试结果截断"""

    @pytest.mark.asyncio
    async def test_truncate_large_result(self):
        """测试大结果被截断"""
        registry = ToolRegistry()
        registry.register(MockLargeResultTool())
        executor = ToolExecutor(registry)

        result = await executor.execute("large_result_tool")
        assert result.success is True
        data_str = str(result.data)
        assert len(data_str) <= MAX_RESULT_LENGTH + 100  # 包含截断提示
        assert "结果过长" in data_str
        assert "已截断" in data_str

    @pytest.mark.asyncio
    async def test_no_truncate_normal_result(self):
        """测试正常大小结果不被截断"""
        registry = ToolRegistry()
        registry.register(MockSuccessTool())
        executor = ToolExecutor(registry)

        result = await executor.execute("success_tool", query="short")
        assert result.data == {"query": "short"}
        assert "结果过长" not in str(result.data)

    def test_truncate_result_none_data(self):
        """测试数据为 None 时不截断"""
        result = ToolResult(success=True, data=None)
        truncated = ToolExecutor._truncate_result(result)
        assert truncated.data is None

    def test_truncate_result_exact_limit(self):
        """测试结果刚好等于限制时不截断"""
        result = ToolResult(success=True, data="x" * MAX_RESULT_LENGTH)
        truncated = ToolExecutor._truncate_result(result)
        assert len(truncated.data) == MAX_RESULT_LENGTH
        assert "结果过长" not in str(truncated.data)

    def test_truncate_result_over_limit(self):
        """测试结果超过限制时截断"""
        data = "x" * (MAX_RESULT_LENGTH + 500)
        result = ToolResult(success=True, data=data)
        truncated = ToolExecutor._truncate_result(result)

        data_str = str(truncated.data)
        assert data_str.startswith("x" * MAX_RESULT_LENGTH)
        assert "结果过长" in data_str
        assert "总长度" in data_str


# ============================================================================
# 同步执行测试
# ============================================================================

class TestToolExecutorSync:
    """测试同步执行"""

    def test_execute_sync_success(self):
        """测试同步执行成功（无事件循环时）"""
        registry = ToolRegistry()
        registry.register(MockSuccessTool())
        executor = ToolExecutor(registry)

        result = executor.execute_sync("success_tool", query="test")
        assert result.success is True
        assert result.data == {"query": "test"}

    def test_execute_sync_in_async_context_raises(self):
        """测试在异步上下文中调用同步执行抛出异常"""
        import asyncio

        async def run_in_async():
            registry = ToolRegistry()
            registry.register(MockSuccessTool())
            executor = ToolExecutor(registry)
            with pytest.raises(RuntimeError, match="存在运行中的事件循环"):
                executor.execute_sync("success_tool")

        asyncio.get_event_loop_policy().new_event_loop().run_until_complete(run_in_async())
