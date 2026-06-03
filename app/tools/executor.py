"""
工具执行引擎
模仿 PentAGI 的 tools/executor.go 设计

核心功能：
- 根据工具名执行对应工具
- 记录执行日志和耗时
- 异常捕获和重试
- 结果大小限制（防止 LLM 上下文溢出）
"""

import time
from typing import Optional
from loguru import logger

from app.tools.base import BaseTool, ToolResult
from app.tools.registry import ToolRegistry

# 工具结果最大长度（字符数），超过此长度将被截断
MAX_RESULT_LENGTH = 16_000


class ToolExecutor:
    """
    工具执行引擎

    参考 PentAGI 的 executor.go：
    1. 根据 tool name 查找工具
    2. 验证输入参数
    3. 执行工具
    4. 记录日志
    5. 结果截断/摘要
    6. 返回结果
    """

    def __init__(self, registry: ToolRegistry):
        self._registry = registry

    async def execute(self, tool_name: str, **kwargs) -> ToolResult:
        """
        执行指定工具

        Args:
            tool_name: 工具名称
            **kwargs: 工具参数

        Returns:
            ToolResult: 执行结果
        """
        tool = self._registry.get(tool_name)
        if not tool:
            return ToolResult(
                success=False,
                error=f"工具未找到: {tool_name}。可用工具: {self._registry.names}",
                tool_name=tool_name,
            )

        logger.info(f"正在执行工具: {tool_name}，参数: {list(kwargs.keys())}")
        start = time.monotonic()

        try:
            result = await tool.execute(**kwargs)
            elapsed = time.monotonic() - start

            # 确保 tool_name 填充
            if not result.tool_name:
                result.tool_name = tool_name

            # 结果截断
            result = self._truncate_result(result)

            logger.info(f"工具 {tool_name} 执行完成，耗时: {elapsed:.2f}s，成功: {result.success}")
            return result

        except Exception as e:
            elapsed = time.monotonic() - start
            logger.error(f"工具 {tool_name} 执行失败，耗时: {elapsed:.2f}s，错误: {e}")
            return ToolResult(
                success=False,
                error=str(e),
                tool_name=tool_name,
            )

    def execute_sync(self, tool_name: str, **kwargs) -> ToolResult:
        """同步版本（用于非异步场景）"""
        import asyncio
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            raise RuntimeError("存在运行中的事件循环，请使用异步 execute()")

        return asyncio.run(self.execute(tool_name, **kwargs))

    @staticmethod
    def _truncate_result(result: ToolResult) -> ToolResult:
        """
        截断过长的结果，防止 LLM 上下文溢出
        参考 PentAGI 的 16KB limit + 自动摘要
        """
        if result.data is None:
            return result

        data_str = str(result.data)
        if len(data_str) <= MAX_RESULT_LENGTH:
            return result

        # 截断并添加提示
        truncated = data_str[:MAX_RESULT_LENGTH]
        result.data = truncated + f"\n\n... [结果过长，已截断。总长度: {len(data_str)} 字符]"
        return result
