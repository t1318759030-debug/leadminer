"""公司关系图谱工具测试"""

import pytest
import asyncio
import json
import os
from pathlib import Path

from app.tools.tools.company_graph import CompanyGraphTool, CompanyGraphStore


@pytest.fixture
def temp_store_path():
    """创建临时存储路径"""
    path = os.path.join(os.path.dirname(__file__), f"test_graph_{id(object())}.json")
    yield path
    if os.path.exists(path):
        os.unlink(path)


@pytest.fixture
def store(temp_store_path):
    s = CompanyGraphStore(storage_path=temp_store_path)
    yield s


@pytest.fixture
def persist_fixture(temp_store_path):
    """用于持久化测试的 fixture"""
    yield temp_store_path
    if os.path.exists(temp_store_path):
        os.unlink(temp_store_path)


@pytest.fixture
def tool(temp_store_path):
    return CompanyGraphTool(storage_path=temp_store_path)


class TestCompanyGraphStore:
    def test_add_company(self, store):
        store.add_company("测试公司", industry="科技")
        assert store._graph.has_node("测试公司")
        assert store._graph.nodes["测试公司"]["industry"] == "科技"

    def test_add_relation(self, store):
        store.add_company("公司A")
        store.add_company("公司B")
        store.add_relation("公司A", "公司B", "supplier", confidence=0.9)
        assert store._graph.has_edge("公司A", "公司B")
        edge = store._graph["公司A"]["公司B"]
        assert edge["type"] == "supplier"
        assert edge["confidence"] == 0.9

    def test_get_relations(self, store):
        store.add_company("主公司")
        store.add_company("子公司A")
        store.add_company("供应商B")
        store.add_relation("主公司", "子公司A", "subsidiary")
        store.add_relation("主公司", "供应商B", "supplier")

        relations = store.get_relations("主公司")
        assert len(relations) == 2
        targets = {r["target"] for r in relations}
        assert "子公司A" in targets
        assert "供应商B" in targets

    def test_get_relations_nonexistent(self, store):
        relations = store.get_relations("不存在的公司")
        assert relations == []

    def test_find_common_connections(self, store):
        store.add_company("A")
        store.add_company("B")
        store.add_company("C")
        store.add_relation("A", "C", "partner")
        store.add_relation("B", "C", "partner")

        common = store.find_common_connections("A", "B")
        assert "C" in common

    def test_find_clusters(self, store):
        # 创建一个 3 节点的群落
        store.add_company("A1")
        store.add_company("A2")
        store.add_company("A3")
        store.add_relation("A1", "A2", "partner")
        store.add_relation("A2", "A3", "partner")

        # 创建一个孤立的 2 节点群落（min_size=3 应被过滤）
        store.add_company("B1")
        store.add_company("B2")
        store.add_relation("B1", "B2", "partner")

        clusters = store.find_clusters(min_size=3)
        assert len(clusters) == 1
        assert clusters[0] == ["A1", "A2", "A3"]

    def test_stats(self, store):
        store.add_company("A")
        store.add_company("B")
        store.add_relation("A", "B", "competitor")
        stats = store.stats
        assert stats["nodes"] == 2
        assert stats["edges"] == 1
        assert "competitor" in stats["relation_types"]

    def test_persistence(self, persist_fixture):
        store = CompanyGraphStore(storage_path=persist_fixture)
        store.add_company("持久化公司")
        store.add_company("关联公司")
        store.add_relation("持久化公司", "关联公司", "customer")
        store.save()

        # 从同一文件加载新实例
        store2 = CompanyGraphStore(storage_path=persist_fixture)
        assert store2._graph.has_node("持久化公司")
        assert store2._graph.has_edge("持久化公司", "关联公司")

    def test_get_related_companies(self, store):
        store.add_company("中心公司")
        store.add_company("一度关联")
        store.add_company("二度关联")
        store.add_relation("中心公司", "一度关联", "shareholder")
        store.add_relation("一度关联", "二度关联", "subsidiary")

        related = store.get_related_companies("中心公司", max_depth=2)
        names = {r["name"] for r in related}
        assert "一度关联" in names
        assert "二度关联" in names


class TestCompanyGraphTool:
    @pytest.mark.asyncio
    async def test_add_company(self, tool):
        result = await tool.execute("add_company", company="测试公司", attributes={"industry": "科技"})
        assert result.success is True
        assert "已添加公司" in str(result.data["message"])

    @pytest.mark.asyncio
    async def test_add_company_missing_name(self, tool):
        result = await tool.execute("add_company")
        assert result.success is False
        assert "缺少公司名称" in result.error

    @pytest.mark.asyncio
    async def test_add_relation(self, tool):
        await tool.execute("add_company", company="A")
        await tool.execute("add_company", company="B")
        result = await tool.execute("add_relation", company="A", target_company="B", relation_type="supplier")
        assert result.success is True

    @pytest.mark.asyncio
    async def test_add_relation_missing_params(self, tool):
        result = await tool.execute("add_relation", company="A")
        assert result.success is False

    @pytest.mark.asyncio
    async def test_add_relation_invalid_type(self, tool):
        result = await tool.execute("add_relation", company="A", target_company="B", relation_type="invalid_type")
        assert result.success is False

    @pytest.mark.asyncio
    async def test_get_relations(self, tool):
        await tool.execute("add_company", company="查询公司")
        result = await tool.execute("get_relations", company="查询公司")
        assert result.success is True
        assert result.data["company"] == "查询公司"
        assert result.data["count"] == 0

    @pytest.mark.asyncio
    async def test_find_related(self, tool):
        await tool.execute("add_company", company="主公司")
        result = await tool.execute("find_related", company="主公司", max_depth=2)
        assert result.success is True
        assert result.data["count"] == 0

    @pytest.mark.asyncio
    async def test_find_clusters(self, tool):
        result = await tool.execute("find_clusters")
        assert result.success is True
        assert "clusters" in result.data

    @pytest.mark.asyncio
    async def test_get_stats(self, tool):
        result = await tool.execute("get_stats")
        assert result.success is True
        assert "nodes" in result.data
        assert "edges" in result.data

    @pytest.mark.asyncio
    async def test_unknown_action(self, tool):
        result = await tool.execute("unknown_action")
        assert result.success is False
        assert "未知操作" in result.error
