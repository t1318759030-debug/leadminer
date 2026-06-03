"""
工具注册表
模仿 PentAGI 的 tools/registry.go 设计

核心功能：
- 注册/注销工具
- 按类型查询工具
- 按名称查找工具
- 生成 LLM function calling 定义列表
"""

from typing import Optional
from loguru import logger

from app.tools.base import BaseTool, ToolType


class ToolRegistry:
    """
    工具注册表（单例模式）

    设计参考：PentAGI 的 tools/registry.go
    - toolsTypeMapping: 工具名称 → 工具类型映射
    - registryDefinitions: 工具名称 → LLM 定义映射
    """

    def __init__(self):
        self._tools: dict[str, BaseTool] = {}
        self._type_mapping: dict[str, ToolType] = {}

    def register(self, tool: BaseTool) -> None:
        """注册一个工具"""
        if not tool.name or tool.name == "unnamed":
            raise ValueError(f"工具名称不能为空: {tool}")
        if tool.name in self._tools:
            logger.warning(f"工具 {tool.name} 已存在，将被覆盖")
        self._tools[tool.name] = tool
        self._type_mapping[tool.name] = tool.tool_type
        logger.info(f"已注册工具: {tool.name} ({tool.tool_type.value})")

    def unregister(self, name: str) -> Optional[BaseTool]:
        """注销一个工具"""
        tool = self._tools.pop(name, None)
        self._type_mapping.pop(name, None)
        if tool:
            logger.info(f"已注销工具: {name}")
        return tool

    def get(self, name: str) -> Optional[BaseTool]:
        """按名称获取工具"""
        return self._tools.get(name)

    def get_by_type(self, tool_type: ToolType) -> list[BaseTool]:
        """按类型获取工具列表"""
        return [t for t in self._tools.values() if t.tool_type == tool_type]

    def get_all(self) -> dict[str, BaseTool]:
        """获取所有工具"""
        return dict(self._tools)

    def get_llm_definitions(self) -> list[dict]:
        """
        生成所有工具的 LLM function calling 定义列表
        用于传给 LLM，让它自主决定调用哪些工具
        """
        return [tool.to_llm_definition() for tool in self._tools.values()]

    def get_type_mapping(self) -> dict[str, str]:
        """获取工具名称→类型的字符串映射（用于日志和前端展示）"""
        return {name: tt.value for name, tt in self._type_mapping.items()}

    @property
    def count(self) -> int:
        return len(self._tools)

    @property
    def names(self) -> list[str]:
        return list(self._tools.keys())

    def __repr__(self) -> str:
        return f"<ToolRegistry: {self.count} tools: {self.names}>"


# 全局单例
registry = ToolRegistry()
