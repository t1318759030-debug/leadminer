"""
测试配置（增强版）
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import app.models  # noqa: F401


@pytest.fixture(autouse=True, scope="session")
def _session_db():
    """会话级数据库：创建一次，会话结束删除"""
    from app.database import Base, engine
    Base.metadata.create_all(bind=engine)
    yield
    try:
        Base.metadata.drop_all(bind=engine)
    except Exception:
        pass


def _clean_tables():
    from app.database import engine, Base as _Base
    from sqlalchemy import text, inspect
    with engine.connect() as conn:
        conn.execute(text("PRAGMA foreign_keys = OFF"))
        insp = inspect(engine)
        existing_tables = set(insp.get_table_names())
        for table in reversed(_Base.metadata.sorted_tables):
            if table.name in existing_tables:
                try:
                    conn.execute(table.delete())
                except Exception:
                    pass
        conn.execute(text("PRAGMA foreign_keys = ON"))
        conn.commit()


@pytest.fixture(autouse=True)
def _clean_db():
    """每个测试前后清理数据（不删表）"""
    _clean_tables()
    yield
    _clean_tables()


@pytest.fixture(scope="session")
def client():
    """会话级测试客户端，禁用 CSRF 和 API Key"""
    with patch("app.config.settings.CSRF_ENABLED", False), \
         patch("app.config.settings.API_KEY_ENABLED", False):
        from app.main import app
        from fastapi.testclient import TestClient
        with TestClient(app, raise_server_exceptions=False) as c:
            yield c


@pytest.fixture
def event_loop():
    """创建事件循环"""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def mock_httpx_client():
    """模拟 httpx 客户端"""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.text = "<html><body>test</body></html>"
    mock_response.json.return_value = {"items": []}
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.get.return_value = mock_response
    mock_client.post.return_value = mock_response
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    return mock_client


@pytest.fixture
def mock_settings():
    """模拟配置"""
    with patch("app.config.settings") as mock:
        mock.USER_AGENT = "Mozilla/5.0 (Test)"
        mock.SCRAPEGRAPH_API_KEY = "test_key"
        mock.SCRAPEGRAPH_API_BASE = "https://api.test.com/v1"
        mock.GROQ_API_KEY = None
        yield mock


@pytest.fixture
def sample_tool_result():
    """示例工具执行结果"""
    from app.tools.base import ToolResult
    return ToolResult(
        success=True,
        data={"key": "value"},
        tool_name="test_tool",
    )


@pytest.fixture
def mock_llm_response():
    """模拟 LLM 响应"""
    return {
        "choices": [{
            "message": {"content": "测试回复"},
            "finish_reason": "stop"
        }],
        "model": "gpt-4o",
        "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30}
    }
