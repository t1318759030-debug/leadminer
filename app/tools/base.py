"""
工具基类
所有工具都实现这个接口，模仿 PentAGI 的 tools/registry.go 设计

工具分类：
- environment: 环境工具（文件、终端）
- search_network: 网络搜索工具
- search_vector: 向量搜索工具
- agent: 智能体委托工具
- analysis: 分析检测工具
- memory: 记忆存储工具
"""

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Optional
from dataclasses import dataclass
from loguru import logger


class ToolType(Enum):
    """工具类型分类（模仿 PentAGI 的 ToolType）"""
    ENVIRONMENT = "environment"
    SEARCH_NETWORK = "search_network"
    SEARCH_VECTOR = "search_vector"
    AGENT = "agent"
    ANALYSIS = "analysis"
    MEMORY = "memory"


@dataclass
class ToolResult:
    """
    工具执行结果（统一格式）

    Attributes:
        success: 是否成功
        data: 结果数据
        error: 错误信息
        tool_name: 工具名称
        metadata: 附加元数据
    """
    success: bool
    data: Any = None
    error: Optional[str] = None
    tool_name: str = ""
    metadata: Optional[dict] = None


class BaseTool(ABC):
    """
    工具基类
    每个工具必须实现 name、description、tool_type 和 execute 方法

    设计思想借鉴 PentAGI：
    - name/description 让 LLM 能理解工具用途
    - tool_type 用于工具分类和路由
    - input_schema 用于验证输入参数（JSON Schema 格式）
    """

    #: 工具名称（LLM 用这个发现工具）
    name: str = "unnamed"

    #: 工具描述（LLM 用这个理解工具功能）
    description: str = ""

    #: 工具类型（用于分类和权限控制）
    tool_type: ToolType = ToolType.ENVIRONMENT

    @abstractmethod
    async def execute(self, **kwargs) -> ToolResult:
        """
        执行工具

        Args:
            **kwargs: 工具参数（由 input_schema 定义）

        Returns:
            ToolResult: 执行结果
        """
        ...

    @property
    def input_schema(self) -> dict:
        """
        输入参数的 JSON Schema（用于验证和 LLM function calling）
        子类可覆盖以提供具体的参数定义

        默认返回接受任意 kwargs 的宽松 schema
        """
        return {
            "type": "object",
            "properties": {},
            "additionalProperties": True,
        }

    def to_llm_definition(self) -> dict:
        """
        生成 LLM function calling 定义
        格式兼容 OpenAI / Anthropic / 通义千问

        Returns:
            dict: LLM 工具定义
        """
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.input_schema,
            },
        }

    def __repr__(self) -> str:
        return f"<Tool: {self.name} ({self.tool_type.value})>"
