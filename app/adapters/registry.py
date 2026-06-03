"""
适配器注册表
管理所有平台适配器的注册和获取
"""

from typing import Optional
from loguru import logger
from app.adapters.base import BaseSource


class AdapterRegistry:
    """
    适配器注册表

    使用方法：
        registry = AdapterRegistry()
        registry.register(TianyanchaAdapter())
        registry.register(QichachaAdapter())

        # 获取所有已注册的适配器
        adapters = registry.get_all()

        # 获取指定平台的适配器
        adapter = registry.get("tianyancha")
    """

    def __init__(self):
        self._adapters: dict[str, BaseSource] = {}
        self._shared_client = None

    def set_shared_client(self, client) -> None:
        """设置共享的 httpx client"""
        self._shared_client = client

    def get_shared_client(self):
        """获取共享的 httpx client"""
        return self._shared_client

    def register(self, adapter: BaseSource) -> None:
        """注册一个适配器"""
        if adapter.name in self._adapters:
            logger.warning(f"适配器 '{adapter.name}' 已存在，将被覆盖")
        self._adapters[adapter.name] = adapter
        logger.info(f"已注册适配器: {adapter.name}")

    def get(self, name: str) -> Optional[BaseSource]:
        """获取指定名称的适配器"""
        return self._adapters.get(name)

    def get_all(self) -> list[BaseSource]:
        """获取所有已注册的适配器"""
        return list(self._adapters.values())

    def get_available(self) -> list[BaseSource]:
        """获取所有可用的适配器（已配置 API Key 的）"""
        from app.config import settings

        available = []
        for adapter in self._adapters.values():
            # 根据平台名称检查是否有对应的 API Key
            if self._is_available(adapter.name, settings):
                available.append(adapter)
            else:
                logger.debug(f"适配器 '{adapter.name}' 未配置，跳过")
        return available

    def _is_available(self, name: str, settings) -> bool:
        """检查适配器是否可用"""
        free_adapters = {"aiqicha", "search_engine", "wangshang114", "gsxt", "scrape_graph", "alibaba"}
        if name in free_adapters:
            return True

        checks = {
            "tianyancha": lambda s: s.TIANYANCHA_API_KEY is not None,
            "qichacha": lambda s: s.QICHACHA_API_KEY is not None,
        }
        check = checks.get(name)
        if check is None:
            logger.warning(f"未知适配器: {name}")
            return False
        return check(settings)

    @property
    def count(self) -> int:
        return len(self._adapters)

    def __repr__(self):
        return f"<AdapterRegistry(count={self.count}, adapters={list(self._adapters.keys())})>"


# 全局适配器注册表
registry = AdapterRegistry()
