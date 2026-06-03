"""
速率限制器
独立模块，避免 app.main 与路由之间的循环导入

注意：slowapi 0.1.x 在初始化时通过 starlette.config.Config 读取 .env，
Windows GBK 环境下读 UTF-8 编码的 .env 会抛 UnicodeDecodeError。
这里通过 monkeypatch Config._read_file 强制使用 UTF-8 编码解决。
"""

import starlette.config as _st_config

_OrigConfig = _st_config.Config


class _Utf8Config(_OrigConfig):
    """强制 UTF-8 编码读取 .env 文件的 Config 子类"""

    def _read_file(self, file_path: str) -> dict:  # type: ignore[override]
        file_values: dict[str, str] = {}
        with open(file_path, encoding="utf-8") as f:
            for line in f.readlines():
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    key, _, value = line.partition("=")
                    file_values[key.strip()] = value.strip()
        return file_values


_st_config.Config = _Utf8Config  # type: ignore[misc]

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
