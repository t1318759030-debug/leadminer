"""
测试工具基类模块
测试: ToolType, ToolResult, BaseTool
"""

import pytest
from app.tools.base import ToolType, ToolResult, BaseTool


# ============================================================================
# ToolType 测试
# ============================================================================

class TestToolType:
    """测试工具类型枚举"""

    def test_tool_type_values(self):
        """验证所有工具类型枚举值存在"""
        assert ToolType.ENVIRONMENT.value == "environment"
        assert ToolType.SEARCH_NETWORK.value == "search_network"
        assert ToolType.SEARCH_VECTOR.value == "search_vector"
        assert ToolType.AGENT.value == "agent"
        assert ToolType.ANALYSIS.value == "analysis"
        assert ToolType.MEMORY.value == "memory"

    def test_tool_type_count(self):
        """验证工具类型数量"""
        assert len(ToolType) == 6

    def test_tool_type_from_string(self):
        """验证可以从字符串创建"""
        env = ToolType("environment")
        assert env == ToolType.ENVIRONMENT


# ============================================================================
# ToolResult 测试
# ============================================================================

class TestToolResult:
    """测试工具执行结果数据类"""

    def test_success_result(self):
        """测试成功结果"""
        result = ToolResult(
            success=True,
            data={"key": "value"},
            tool_name="test_tool",
        )
        assert result.success is True
        assert result.data == {"key": "value"}
        assert result.error is None
        assert result.tool_name == "test_tool"

    def test_error_result(self):
        """测试错误结果"""
        result = ToolResult(
            success=False,
            error="连接失败",
            tool_name="test_tool",
        )
        assert result.success is False
        assert result.error == "连接失败"
        assert result.data is None

    def test_default_values(self):
        """测试默认值"""
        result = ToolResult(success=True)
        assert result.data is None
        assert result.error is None
        assert result.tool_name == ""
        assert result.metadata is None

    def test_result_with_metadata(self):
        """测试带元数据的结果"""
        result = ToolResult(
            success=True,
            data="data",
            metadata={"page": 1, "total": 100},
        )
        assert result.metadata == {"page": 1, "total": 100}

    def test_result_with_none_data(self):
        """测试数据为 None 的结果"""
        result = ToolResult(success=True, data=None)
        assert result.data is None

    def test_result_with_empty_string_data(self):
        """测试空字符串数据"""
        result = ToolResult(success=True, data="")
        assert result.data == ""

    def test_result_with_complex_data(self):
        """测试复杂数据类型"""
        data = {
            "companies": [{"name": "test", "url": "http://test.com"}],
            "count": 1,
        }
        result = ToolResult(success=True, data=data)
        assert result.data["count"] == 1
        assert len(result.data["companies"]) == 1


# ============================================================================
# BaseTool 测试
# ============================================================================

class TestBaseTool:
    """测试工具基类"""

    def test_base_tool_is_abstract(self):
        """验证 BaseTool 是抽象类，不能直接实例化"""
        with pytest.raises(TypeError):
            BaseTool()

    def test_concrete_tool_implementation(self):
        """测试具体的工具实现"""
        class ConcreteTool(BaseTool):
            name = "concrete_tool"
            description = "测试工具"
            tool_type = ToolType.ENVIRONMENT

            async def execute(self, **kwargs):
                return ToolResult(success=True, data=kwargs)

        tool = ConcreteTool()
        assert tool.name == "concrete_tool"
        assert tool.description == "测试工具"
        assert tool.tool_type == ToolType.ENVIRONMENT

    @pytest.mark.asyncio
    async def test_concrete_tool_execute(self):
        """测试工具执行方法"""
        class ConcreteTool(BaseTool):
            name = "concrete_tool"
            description = "测试工具"
            tool_type = ToolType.ENVIRONMENT

            async def execute(self, **kwargs):
                return ToolResult(success=True, data=kwargs)

        tool = ConcreteTool()
        result = await tool.execute(query="test")
        assert result.success is True
        assert result.data == {"query": "test"}

    def test_default_input_schema(self):
        """测试默认输入 schema"""
        class ConcreteTool(BaseTool):
            name = "concrete_tool"

            async def execute(self, **kwargs):
                return ToolResult(success=True)

        tool = ConcreteTool()
        schema = tool.input_schema
        assert schema["type"] == "object"
        assert schema["properties"] == {}
        assert schema["additionalProperties"] is True

    def test_custom_input_schema(self):
        """测试自定义输入 schema"""
        class ConcreteTool(BaseTool):
            name = "concrete_tool"

            @property
            def input_schema(self):
                return {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                    },
                    "required": ["query"],
                }

            async def execute(self, **kwargs):
                return ToolResult(success=True)

        tool = ConcreteTool()
        schema = tool.input_schema
        assert "query" in schema["properties"]
        assert "query" in schema["required"]

    def test_to_llm_definition(self):
        """测试生成 LLM 定义"""
        class ConcreteTool(BaseTool):
            name = "search_tool"
            description = "搜索企业信息"
            tool_type = ToolType.SEARCH_NETWORK

            @property
            def input_schema(self):
                return {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                }

            async def execute(self, **kwargs):
                return ToolResult(success=True)

        tool = ConcreteTool()
        llm_def = tool.to_llm_definition()

        assert llm_def["type"] == "function"
        assert llm_def["function"]["name"] == "search_tool"
        assert llm_def["function"]["description"] == "搜索企业信息"
        assert llm_def["function"]["parameters"]["properties"] == {"query": {"type": "string"}}

    def test_tool_repr(self):
        """测试工具 repr 输出"""
        class ConcreteTool(BaseTool):
            name = "test_tool"
            tool_type = ToolType.ENVIRONMENT

            async def execute(self, **kwargs):
                return ToolResult(success=True)

        tool = ConcreteTool()
        assert repr(tool) == "<Tool: test_tool (environment)>"

    def test_default_class_attributes(self):
        """测试默认类属性"""
        class MinimalTool(BaseTool):
            async def execute(self, **kwargs):
                return ToolResult(success=True)

        tool = MinimalTool()
        assert tool.name == "unnamed"
        assert tool.description == ""
        assert tool.tool_type == ToolType.ENVIRONMENT

    @pytest.mark.asyncio
    async def test_tool_execution_error(self):
        """测试工具执行错误"""
        class FailingTool(BaseTool):
            name = "failing_tool"

            async def execute(self, **kwargs):
                return ToolResult(success=False, error="模拟错误")

        tool = FailingTool()
        result = await tool.execute()
        assert result.success is False
        assert result.error == "模拟错误"
