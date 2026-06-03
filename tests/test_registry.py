"""
测试工具注册表模块
测试: ToolRegistry
"""

import pytest
from unittest.mock import patch
from app.tools.base import BaseTool, ToolResult, ToolType
from app.tools.registry import ToolRegistry


class MockTool(BaseTool):
    """模拟工具（用于测试）"""
    name = "mock_tool"
    description = "模拟测试工具"
    tool_type = ToolType.ENVIRONMENT

    async def execute(self, **kwargs):
        return ToolResult(success=True, data=kwargs)


class MockSearchTool(BaseTool):
    """模拟搜索工具"""
    name = "mock_search"
    description = "模拟搜索工具"
    tool_type = ToolType.SEARCH_NETWORK

    async def execute(self, **kwargs):
        return ToolResult(success=True, data={"results": []})


# ============================================================================
# ToolRegistry 基础测试
# ============================================================================

class TestToolRegistryInit:
    """测试注册表初始化"""

    def test_new_registry_is_empty(self):
        """测试新注册表为空"""
        registry = ToolRegistry()
        assert registry.count == 0
        assert registry.names == []
        assert registry.get_all() == {}

    def test_registry_repr_empty(self):
        """测试空注册表的 repr"""
        registry = ToolRegistry()
        assert repr(registry) == "<ToolRegistry: 0 tools: []>"


# ============================================================================
# 注册测试
# ============================================================================

class TestToolRegistryRegister:
    """测试工具注册"""

    def test_register_tool(self):
        """测试注册工具"""
        registry = ToolRegistry()
        tool = MockTool()
        registry.register(tool)

        assert registry.count == 1
        assert "mock_tool" in registry.names
        assert registry.get("mock_tool") is tool

    def test_register_multiple_tools(self):
        """测试注册多个工具"""
        registry = ToolRegistry()
        registry.register(MockTool())
        registry.register(MockSearchTool())

        assert registry.count == 2
        assert "mock_tool" in registry.names
        assert "mock_search" in registry.names

    def test_register_overwrites_existing(self):
        """测试注册同名工具会覆盖（并发出警告）"""
        registry = ToolRegistry()
        tool1 = MockTool()
        tool1.description = "版本 1"
        registry.register(tool1)

        tool2 = MockTool()
        tool2.description = "版本 2"

        with patch("app.tools.registry.logger") as mock_logger:
            registry.register(tool2)
            mock_logger.warning.assert_called_once()

        assert registry.count == 1
        assert registry.get("mock_tool").description == "版本 2"

    def test_register_empty_name_raises(self):
        """测试空名称工具注册抛出异常"""
        registry = ToolRegistry()

        class EmptyNameTool(BaseTool):
            name = ""

            async def execute(self, **kwargs):
                return ToolResult(success=True)

        with pytest.raises(ValueError, match="工具名称不能为空"):
            registry.register(EmptyNameTool())

    def test_register_unnamed_tool_raises(self):
        """测试 unnamed 名称工具注册抛出异常"""
        registry = ToolRegistry()

        class UnnamedTool(BaseTool):
            async def execute(self, **kwargs):
                return ToolResult(success=True)

        with pytest.raises(ValueError, match="工具名称不能为空"):
            registry.register(UnnamedTool())

    def test_register_logs_success(self):
        """测试注册时记录日志"""
        registry = ToolRegistry()
        with patch("app.tools.registry.logger") as mock_logger:
            registry.register(MockTool())
            mock_logger.info.assert_called_once()
            assert "mock_tool" in mock_logger.info.call_args[0][0]


# ============================================================================
# 注销测试
# ============================================================================

class TestToolRegistryUnregister:
    """测试工具注销"""

    def test_unregister_existing_tool(self):
        """测试注销已存在的工具"""
        registry = ToolRegistry()
        tool = MockTool()
        registry.register(tool)

        removed = registry.unregister("mock_tool")
        assert removed is tool
        assert registry.count == 0
        assert "mock_tool" not in registry.names

    def test_unregister_nonexistent_tool(self):
        """测试注销不存在的工具返回 None"""
        registry = ToolRegistry()
        removed = registry.unregister("nonexistent")
        assert removed is None
        assert registry.count == 0

    def test_unregister_logs_success(self):
        """测试注销时记录日志"""
        registry = ToolRegistry()
        registry.register(MockTool())

        with patch("app.tools.registry.logger") as mock_logger:
            registry.unregister("mock_tool")
            mock_logger.info.assert_called_once()


# ============================================================================
# 查询测试
# ============================================================================

class TestToolRegistryGet:
    """测试工具查询"""

    def test_get_existing_tool(self):
        """测试获取已存在的工具"""
        registry = ToolRegistry()
        registry.register(MockTool())
        tool = registry.get("mock_tool")
        assert tool is not None
        assert tool.name == "mock_tool"

    def test_get_nonexistent_tool(self):
        """测试获取不存在的工具返回 None"""
        registry = ToolRegistry()
        tool = registry.get("nonexistent")
        assert tool is None

    def test_get_by_type(self):
        """测试按类型获取工具"""
        registry = ToolRegistry()
        registry.register(MockTool())  # ENVIRONMENT
        registry.register(MockSearchTool())  # SEARCH_NETWORK

        env_tools = registry.get_by_type(ToolType.ENVIRONMENT)
        assert len(env_tools) == 1
        assert env_tools[0].name == "mock_tool"

        search_tools = registry.get_by_type(ToolType.SEARCH_NETWORK)
        assert len(search_tools) == 1
        assert search_tools[0].name == "mock_search"

    def test_get_by_type_no_match(self):
        """测试按类型获取无匹配返回空列表"""
        registry = ToolRegistry()
        registry.register(MockTool())

        agent_tools = registry.get_by_type(ToolType.AGENT)
        assert agent_tools == []

    def test_get_all(self):
        """测试获取所有工具"""
        registry = ToolRegistry()
        registry.register(MockTool())
        registry.register(MockSearchTool())

        all_tools = registry.get_all()
        assert len(all_tools) == 2
        assert "mock_tool" in all_tools
        assert "mock_search" in all_tools

    def test_get_all_returns_copy(self):
        """测试 get_all 返回副本，不影响内部状态"""
        registry = ToolRegistry()
        registry.register(MockTool())

        all_tools = registry.get_all()
        all_tools.clear()

        # 内部状态不应被影响
        assert registry.count == 1

    def test_type_mapping(self):
        """测试获取类型映射"""
        registry = ToolRegistry()
        registry.register(MockTool())
        registry.register(MockSearchTool())

        mapping = registry.get_type_mapping()
        assert mapping == {
            "mock_tool": "environment",
            "mock_search": "search_network",
        }

    def test_type_mapping_empty(self):
        """测试空注册表的类型映射"""
        registry = ToolRegistry()
        mapping = registry.get_type_mapping()
        assert mapping == {}


# ============================================================================
# LLM 定义测试
# ============================================================================

class TestToolRegistryLLMDefinitions:
    """测试 LLM 定义生成"""

    def test_get_llm_definitions(self):
        """测试生成 LLM 定义列表"""
        registry = ToolRegistry()
        registry.register(MockTool())

        definitions = registry.get_llm_definitions()
        assert len(definitions) == 1
        assert definitions[0]["type"] == "function"
        assert definitions[0]["function"]["name"] == "mock_tool"

    def test_get_llm_definitions_multiple(self):
        """测试生成多个工具的 LLM 定义"""
        registry = ToolRegistry()
        registry.register(MockTool())
        registry.register(MockSearchTool())

        definitions = registry.get_llm_definitions()
        assert len(definitions) == 2
        names = [d["function"]["name"] for d in definitions]
        assert "mock_tool" in names
        assert "mock_search" in names

    def test_get_llm_definitions_empty(self):
        """测试空注册表返回空列表"""
        registry = ToolRegistry()
        definitions = registry.get_llm_definitions()
        assert definitions == []


# ============================================================================
# 全局单例测试
# ============================================================================

class TestGlobalRegistry:
    """测试全局注册表单例"""

    def test_global_singleton_exists(self):
        """测试全局单例存在"""
        from app.tools.registry import registry
        assert isinstance(registry, ToolRegistry)

    def test_global_singleton_is_same_instance(self):
        """测试多次导入得到同一实例"""
        from app.tools.registry import registry as r1
        from app.tools.registry import registry as r2
        assert r1 is r2
