"""
工具执行引擎测试
"""

import pytest
from app.tools.executor import ToolExecutor, MAX_RESULT_LENGTH
from app.tools.registry import ToolRegistry
from app.tools.base import BaseTool, ToolResult, ToolType


class SuccessTool(BaseTool):
    name = "success_tool"
    description = "Always succeeds"
    tool_type = ToolType.ENVIRONMENT

    async def execute(self, **kwargs) -> ToolResult:
        return ToolResult(success=True, data=kwargs, tool_name=self.name)


class FailTool(BaseTool):
    name = "fail_tool"
    description = "Always fails"
    tool_type = ToolType.ENVIRONMENT

    async def execute(self, **kwargs) -> ToolResult:
        return ToolResult(success=False, error="intentional failure", tool_name=self.name)


class RaiseTool(BaseTool):
    name = "raise_tool"
    description = "Raises exception"
    tool_type = ToolType.ENVIRONMENT

    async def execute(self, **kwargs) -> ToolResult:
        raise ValueError("boom!")


@pytest.fixture
def registry():
    r = ToolRegistry()
    r.register(SuccessTool())
    r.register(FailTool())
    r.register(RaiseTool())
    return r


@pytest.fixture
def executor(registry):
    return ToolExecutor(registry)


class TestToolExecutor:
    """ToolExecutor 测试"""

    @pytest.mark.asyncio
    async def test_execute_success(self, executor):
        result = await executor.execute("success_tool", key="value")
        assert result.success is True
        assert result.data == {"key": "value"}
        assert result.tool_name == "success_tool"

    @pytest.mark.asyncio
    async def test_execute_failure(self, executor):
        result = await executor.execute("fail_tool")
        assert result.success is False
        assert result.error == "intentional failure"

    @pytest.mark.asyncio
    async def test_execute_exception(self, executor):
        result = await executor.execute("raise_tool")
        assert result.success is False
        assert "boom!" in result.error

    @pytest.mark.asyncio
    async def test_execute_not_found(self, executor):
        result = await executor.execute("nonexistent_tool")
        assert result.success is False
        assert "nonexistent" in result.error

    @pytest.mark.asyncio
    async def test_truncate_result(self, executor):
        class LongResultTool(BaseTool):
            name = "long_tool"
            description = "Returns long result"
            tool_type = ToolType.ENVIRONMENT

            async def execute(self, **kwargs) -> ToolResult:
                return ToolResult(success=True, data="A" * 20000, tool_name=self.name)

        executor._registry.register(LongResultTool())
        result = await executor.execute("long_tool")
        assert len(result.data) <= MAX_RESULT_LENGTH + 100  # 截断 + 提示信息
        assert "截断" in result.data


class TestTruncateResult:
    """截断逻辑测试"""

    def test_no_truncate_needed(self):
        result = ToolResult(success=True, data="short")
        truncated = ToolExecutor._truncate_result(result)
        assert truncated is result

    def test_truncate_none_data(self):
        result = ToolResult(success=True, data=None)
        truncated = ToolExecutor._truncate_result(result)
        assert truncated.data is None
