"""
工具注册
在应用启动时注册所有工具到注册表
"""

from app.tools.registry import registry
from app.tools.tools import (
    MultiSearchTool,
    BrowserTool,
    TechStackTool,
    SubdomainFinderTool,
    VectorMemoryTool,
    CompanyGraphTool,
)


def register_all_tools():
    """注册所有工具"""
    registry.register(MultiSearchTool())
    registry.register(BrowserTool())
    registry.register(TechStackTool())
    registry.register(SubdomainFinderTool())
    registry.register(VectorMemoryTool())
    registry.register(CompanyGraphTool())
    return registry
