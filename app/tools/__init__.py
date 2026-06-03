"""
工具模块
模仿 PentAGI 的多工具系统架构，为 xiaoshougognju 提供可扩展的工具能力

模块结构：
- base.py: 工具基类和结果类型
- registry.py: 工具注册表
- executor.py: 工具执行引擎
- sandbox.py: 沙盒执行环境
- tools/: 具体工具实现
"""

from app.tools.base import BaseTool, ToolResult, ToolType
from app.tools.registry import registry
from app.tools.executor import ToolExecutor

__all__ = ["BaseTool", "ToolResult", "ToolType", "registry", "ToolExecutor"]
