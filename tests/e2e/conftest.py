"""
E2E 测试配置
启动 FastAPI 应用，配置 Playwright fixture
"""

import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests

PROJECT_ROOT = Path(__file__).parent.parent.parent
BASE_URL = "http://127.0.0.1:8000"
STARTUP_TIMEOUT = 30


def _wait_for_server(url: str, timeout: int = STARTUP_TIMEOUT) -> bool:
    """轮询等待服务器就绪"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            resp = requests.get(f"{url}/health", timeout=2)
            if resp.status_code == 200:
                return True
        except requests.ConnectionError:
            pass
        time.sleep(0.5)
    return False


@pytest.fixture(scope="session")
def server_process():
    """
    会话级 fixture：启动 uvicorn 服务器进程
    测试前需要确保端口 8000 未被占用，或应用已运行
    """
    existing = _wait_for_server(BASE_URL, timeout=2)
    if existing:
        yield
        return

    env = {
        **dict(__import__("os").environ),
        "API_KEY_ENABLED": "false",
        "SCHEDULER_AUTO_VERIFY": "false",
        "SCHEDULER_STATUS_MONITOR": "false",
        "SCHEDULER_CONTACT_REFRESH": "false",
    }

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    ready = _wait_for_server(BASE_URL, timeout=STARTUP_TIMEOUT)
    if not ready:
        proc.terminate()
        proc.wait(timeout=5)
        pytest.fail("服务器启动超时")

    yield

    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.fixture(scope="session")
def base_url(server_process) -> str:
    """返回应用基础 URL"""
    return BASE_URL


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    """配置浏览器上下文：视口大小、语言"""
    return {
        **browser_context_args,
        "viewport": {"width": 1440, "height": 900},
        "locale": "zh-CN",
    }


@pytest.fixture(autouse=True)
def _clear_local_storage(page):
    """每个测试前清空 localStorage，避免主题等状态残留"""
    yield
    try:
        page.evaluate("localStorage.clear()")
    except Exception:
        pass
