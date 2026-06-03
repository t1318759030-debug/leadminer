"""
工具注册表测试
"""

import pytest
from app.tools.registry import ToolRegistry
from app.tools.base import BaseTool, ToolResult, ToolType


class FakeTool(BaseTool):
    name = "fake_tool"
    description = "Fake tool for testing"
    tool_type = ToolType.ENVIRONMENT

    async def execute(self, **kwargs) -> ToolResult:
        return ToolResult(success=True, data=kwargs, tool_name=self.name)


class FakeSearchTool(BaseTool):
    name = "fake_search"
    description = "Fake search tool"
    tool_type = ToolType.SEARCH_NETWORK

    async def execute(self, **kwargs) -> ToolResult:
        return ToolResult(success=True, data={"results": []}, tool_name=self.name)


@pytest.fixture
def registry():
    return ToolRegistry()


class TestToolRegistry:
    """ToolRegistry 测试"""

    def test_register(self, registry):
        tool = FakeTool()
        registry.register(tool)
        assert registry.count == 1
        assert "fake_tool" in registry.names

    def test_unregister(self, registry):
        tool = FakeTool()
        registry.register(tool)
        removed = registry.unregister("fake_tool")
        assert removed is tool
        assert registry.count == 0

    def test_unregister_nonexistent(self, registry):
        result = registry.unregister("nonexistent")
        assert result is None

    def test_get(self, registry):
        tool = FakeTool()
        registry.register(tool)
        retrieved = registry.get("fake_tool")
        assert retrieved is tool
        assert registry.get("nonexistent") is None

    def test_get_by_type(self, registry):
        registry.register(FakeTool())
        registry.register(FakeSearchTool())
        search_tools = registry.get_by_type(ToolType.SEARCH_NETWORK)
        env_tools = registry.get_by_type(ToolType.ENVIRONMENT)
        assert len(search_tools) == 1
        assert len(env_tools) == 1
        assert search_tools[0].name == "fake_search"

    def test_get_all(self, registry):
        registry.register(FakeTool())
        registry.register(FakeSearchTool())
        all_tools = registry.get_all()
        assert len(all_tools) == 2
        assert "fake_tool" in all_tools
        assert "fake_search" in all_tools

    def test_llm_definitions(self, registry):
        registry.register(FakeTool())
        defs = registry.get_llm_definitions()
        assert len(defs) == 1
        assert defs[0]["type"] == "function"
        assert defs[0]["function"]["name"] == "fake_tool"

    def test_type_mapping(self, registry):
        registry.register(FakeTool())
        registry.register(FakeSearchTool())
        mapping = registry.get_type_mapping()
        assert mapping["fake_tool"] == "environment"
        assert mapping["fake_search"] == "search_network"

    def test_register_overwrite(self, registry):
        tool1 = FakeTool()
        tool2 = FakeTool()
        registry.register(tool1)
        registry.register(tool2)
        assert registry.count == 1
        assert registry.get("fake_tool") is tool2

    def test_repr(self, registry):
        registry.register(FakeTool())
        r = repr(registry)
        assert "ToolRegistry" in r
        assert "1 tools" in r
