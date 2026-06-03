"""
工具基类测试
"""

import pytest
from app.tools.base import BaseTool, ToolResult, ToolType


class ConcreteTool(BaseTool):
    """用于测试的具体工具实现"""
    name = "test_tool"
    description = "测试工具"
    tool_type = ToolType.ENVIRONMENT

    async def execute(self, **kwargs) -> ToolResult:
        return ToolResult(success=True, data=kwargs, tool_name=self.name)


class TestToolResult:
    """ToolResult 测试"""

    def test_success_result(self):
        result = ToolResult(success=True, data={"key": "value"}, tool_name="test")
        assert result.success is True
        assert result.data == {"key": "value"}
        assert result.tool_name == "test"
        assert result.error is None

    def test_error_result(self):
        result = ToolResult(success=False, error="something failed", tool_name="test")
        assert result.success is False
        assert result.error == "something failed"
        assert result.data is None

    def test_default_values(self):
        result = ToolResult(success=True)
        assert result.data is None
        assert result.error is None
        assert result.tool_name == ""
        assert result.metadata is None


class TestBaseTool:
    """BaseTool 测试"""

    def test_tool_defaults(self):
        tool = ConcreteTool()
        assert tool.name == "test_tool"
        assert tool.description == "测试工具"
        assert tool.tool_type == ToolType.ENVIRONMENT

    def test_input_schema_default(self):
        tool = ConcreteTool()
        schema = tool.input_schema
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is True

    def test_llm_definition(self):
        tool = ConcreteTool()
        definition = tool.to_llm_definition()
        assert definition["type"] == "function"
        assert definition["function"]["name"] == "test_tool"
        assert definition["function"]["description"] == "测试工具"
        assert "parameters" in definition["function"]

    def test_repr(self):
        tool = ConcreteTool()
        assert repr(tool) == "<Tool: test_tool (environment)>"

    @pytest.mark.asyncio
    async def test_execute(self):
        tool = ConcreteTool()
        result = await tool.execute(foo="bar")
        assert result.success is True
        assert result.data == {"foo": "bar"}
        assert result.tool_name == "test_tool"


class TestToolType:
    """ToolType 枚举测试"""

    def test_tool_type_values(self):
        assert ToolType.ENVIRONMENT.value == "environment"
        assert ToolType.SEARCH_NETWORK.value == "search_network"
        assert ToolType.SEARCH_VECTOR.value == "search_vector"
        assert ToolType.AGENT.value == "agent"
        assert ToolType.ANALYSIS.value == "analysis"
        assert ToolType.MEMORY.value == "memory"
