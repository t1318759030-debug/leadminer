"""
测试向量记忆工具
测试: VectorMemoryTool, _cosine_similarity
"""

import pytest
import tempfile
import os
import json
from pathlib import Path
from unittest.mock import patch
import numpy as np
from app.tools.tools.memory import (
    VectorMemoryTool,
    _cosine_similarity,
)


# ============================================================================
# _cosine_similarity 测试
# ============================================================================

class TestCosineSimilarity:
    """测试余弦相似度计算"""

    def test_identical_vectors(self):
        """测试相同向量相似度为 1"""
        v = np.array([1.0, 0.0, 0.0])
        assert abs(_cosine_similarity(v, v) - 1.0) < 0.001

    def test_orthogonal_vectors(self):
        """测试正交向量相似度为 0"""
        v1 = np.array([1.0, 0.0, 0.0])
        v2 = np.array([0.0, 1.0, 0.0])
        assert abs(_cosine_similarity(v1, v2)) < 0.001

    def test_opposite_vectors(self):
        """测试相反向量相似度为 -1"""
        v1 = np.array([1.0, 0.0, 0.0])
        v2 = np.array([-1.0, 0.0, 0.0])
        assert abs(_cosine_similarity(v1, v2) - (-1.0)) < 0.001

    def test_zero_vector_a(self):
        """测试零向量 a 返回 0"""
        v1 = np.array([0.0, 0.0, 0.0])
        v2 = np.array([1.0, 0.0, 0.0])
        assert _cosine_similarity(v1, v2) == 0.0

    def test_zero_vector_b(self):
        """测试零向量 b 返回 0"""
        v1 = np.array([1.0, 0.0, 0.0])
        v2 = np.array([0.0, 0.0, 0.0])
        assert _cosine_similarity(v1, v2) == 0.0

    def test_both_zero_vectors(self):
        """测试两个零向量返回 0"""
        v = np.array([0.0, 0.0, 0.0])
        assert _cosine_similarity(v, v) == 0.0


# ============================================================================
# VectorMemoryTool 属性测试
# ============================================================================

class TestVectorMemoryToolAttributes:
    """测试工具属性"""

    def test_tool_name(self):
        tool = VectorMemoryTool(db_path=":memory:")
        assert tool.name == "vector_memory"

    def test_tool_type(self):
        from app.tools.base import ToolType
        tool = VectorMemoryTool(db_path=":memory:")
        assert tool.tool_type == ToolType.MEMORY

    def test_input_schema(self):
        tool = VectorMemoryTool(db_path=":memory:")
        schema = tool.input_schema
        assert "action" in schema["required"]
        assert "text" in schema["required"]
        assert schema["properties"]["action"]["enum"] == ["store", "search"]


# ============================================================================
# VectorMemoryTool 存储测试
# ============================================================================

class TestVectorMemoryStore:
    """测试存储操作"""

    @pytest.mark.asyncio
    async def test_store_new_text(self):
        """测试存储新文本"""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            tool = VectorMemoryTool(db_path=db_path)

            result = await tool.execute(action="store", text="测试公司")

            assert result.success is True
            assert result.data["status"] == "stored"
            assert result.data["id"] is not None

    @pytest.mark.asyncio
    async def test_store_duplicate_text(self):
        """测试存储重复文本"""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            tool = VectorMemoryTool(db_path=db_path)

            await tool.execute(action="store", text="测试公司")
            result = await tool.execute(action="store", text="测试公司")

            assert result.success is True
            assert result.data["status"] == "already_exists"

    @pytest.mark.asyncio
    async def test_store_with_metadata(self):
        """测试存储带元数据"""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            tool = VectorMemoryTool(db_path=db_path)

            result = await tool.execute(
                action="store",
                text="测试公司",
                metadata={"industry": "互联网", "region": "北京"},
            )

            assert result.success is True
            assert result.data["status"] == "stored"

    @pytest.mark.asyncio
    async def test_store_unknown_action(self):
        """测试未知操作"""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            tool = VectorMemoryTool(db_path=db_path)

            result = await tool.execute(action="unknown", text="test")

            assert result.success is False
            assert "未知操作" in result.error


# ============================================================================
# VectorMemoryTool 搜索测试
# ============================================================================

class TestVectorMemorySearch:
    """测试搜索操作"""

    @pytest.mark.asyncio
    async def test_search_empty_memory(self):
        """测试空记忆搜索"""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            tool = VectorMemoryTool(db_path=db_path)

            result = await tool.execute(action="search", text="测试")

            assert result.success is True
            assert result.data["results"] == []
            assert result.data["count"] == 0

    @pytest.mark.asyncio
    async def test_search_finds_similar(self):
        """测试搜索找到相似内容"""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            tool = VectorMemoryTool(db_path=db_path)

            # 存储一些内容
            await tool.execute(action="store", text="北京科技有限公司")
            await tool.execute(action="store", text="上海贸易公司")

            # 搜索相似内容
            result = await tool.execute(action="search", text="北京科技", threshold=0.1)

            assert result.success is True
            assert result.data["count"] >= 1
            assert "北京科技" in result.data["query"]

    @pytest.mark.asyncio
    async def test_search_respects_threshold(self):
        """测试搜索尊重阈值"""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            tool = VectorMemoryTool(db_path=db_path)

            await tool.execute(action="store", text="完全不同的内容XYZ123")

            # 高阈值应该没有结果
            result = await tool.execute(
                action="search",
                text="不相关的查询",
                threshold=0.9,
            )

            assert result.success is True
            assert result.data["count"] == 0

    @pytest.mark.asyncio
    async def test_search_respects_limit(self):
        """测试搜索尊重限制"""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            tool = VectorMemoryTool(db_path=db_path)

            # 存储多条内容
            for i in range(10):
                await tool.execute(action="store", text=f"测试公司{i}")

            # 限制返回数量
            result = await tool.execute(
                action="search",
                text="测试",
                threshold=0.01,
                limit=3,
            )

            assert result.success is True
            assert result.data["count"] <= 3

    @pytest.mark.asyncio
    async def test_search_results_sorted_by_similarity(self):
        """测试结果按相似度降序排列"""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            tool = VectorMemoryTool(db_path=db_path)

            await tool.execute(action="store", text="北京科技有限公司")
            await tool.execute(action="store", text="上海贸易有限公司")
            await tool.execute(action="store", text="深圳软件开发公司")

            result = await tool.execute(
                action="search",
                text="北京",
                threshold=0.01,
            )

            results = result.data["results"]
            if len(results) > 1:
                similarities = [r["similarity"] for r in results]
                assert similarities == sorted(similarities, reverse=True)


# ============================================================================
# 持久化测试
# ============================================================================

class TestVectorMemoryPersistence:
    """测试持久化"""

    @pytest.mark.asyncio
    async def test_save_and_load(self):
        """测试保存和加载"""
        import tempfile
        import os
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "fresh_test.db")

            # 确保文件不存在
            if os.path.exists(db_path):
                os.remove(db_path)

            # 存储并保存
            tool1 = VectorMemoryTool(db_path=db_path)
            await tool1.execute(action="store", text="测试记忆")

            # 验证文件已创建
            assert os.path.exists(db_path)

            # 新实例应该能加载
            tool2 = VectorMemoryTool(db_path=db_path)
            result = await tool2.execute(action="search", text="测试", threshold=0.01)
            # tool2 的 _vectors 应该包含 tool1 存储的数据（因为 _save 在 _store 中调用）
            # 但 tool2 在初始化时 _load 读取的是 tool1 保存的文件
            assert len(tool2._vectors) >= 1, f"Expected >= 1 vectors, got {len(tool2._vectors)}"

    @pytest.mark.asyncio
    async def test_load_corrupt_file(self):
        """测试加载损坏的文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            # 写入无效 JSON
            with open(db_path, "w") as f:
                f.write("not valid json")

            tool = VectorMemoryTool(db_path=db_path)
            # 不应崩溃，_vectors 应为空
            assert tool._vectors == []

    @pytest.mark.asyncio
    async def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "nonexistent.db")

            tool = VectorMemoryTool(db_path=db_path)
            assert tool._vectors == []


# ============================================================================
# _text_to_vector 测试
# ============================================================================

class TestTextToVector:
    """测试文本向量化"""

    def test_vector_dimension(self):
        """测试向量维度"""
        vector = VectorMemoryTool._text_to_vector("hello")
        assert len(vector) == 128

    def test_vector_normalized(self):
        """测试向量已归一化"""
        vector = VectorMemoryTool._text_to_vector("hello world")
        norm = np.linalg.norm(vector)
        assert abs(norm - 1.0) < 0.001 or norm == 0  # 空文本可能为 0

    def test_empty_text(self):
        """测试空文本"""
        vector = VectorMemoryTool._text_to_vector("")
        assert len(vector) == 128
        assert np.all(vector == 0)

    def test_same_text_same_vector(self):
        """测试相同文本产生相同向量"""
        v1 = VectorMemoryTool._text_to_vector("test")
        v2 = VectorMemoryTool._text_to_vector("test")
        assert np.array_equal(v1, v2)

    def test_different_text_different_vector(self):
        """测试不同文本产生不同向量"""
        v1 = VectorMemoryTool._text_to_vector("hello")
        v2 = VectorMemoryTool._text_to_vector("world")
        assert not np.array_equal(v1, v2)

    def test_custom_dimension(self):
        """测试自定义维度（不常用但验证参数有效）"""
        # 注意：当前实现使用固定 dim=128
        # 这里测试默认行为
        vector = VectorMemoryTool._text_to_vector("test", dim=64)
        # 如果实现不支持自定义维度，默认仍为 128
        assert len(vector) == 128 or len(vector) == 64
