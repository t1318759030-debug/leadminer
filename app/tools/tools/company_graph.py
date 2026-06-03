"""
公司关系图谱工具
借鉴 PentAGI 的 Graphiti 知识图谱思路，轻量版实现

功能：
- 记录公司之间的关联关系（股东、子公司、供应商、客户、竞争者）
- 从搜索结果中自动推断关系
- 通过图算法发现潜在关联公司
- 支持 JSON 文件持久化
"""

import json
import time
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field

import networkx as nx
from loguru import logger

from app.tools.base import BaseTool, ToolResult, ToolType


# 关系类型常量
RELATION_TYPES = [
    "shareholder",    # 股东
    "subsidiary",     # 子公司
    "supplier",       # 供应商
    "customer",       # 客户
    "competitor",     # 竞争者
    "partner",        # 合作伙伴
    "same_industry",  # 同行业
    "same_region",    # 同地区
]


class CompanyGraphStore:
    """图存储后端，支持 JSON 持久化"""

    def __init__(self, storage_path: str = "data/company_graph.json"):
        self._path = Path(storage_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._graph = nx.DiGraph()
        self._load()

    def _load(self):
        if self._path.exists():
            content = self._path.read_text(encoding="utf-8")
            if content.strip():
                data = json.loads(content)
                self._graph = nx.node_link_graph(data, directed=True)
                logger.info(f"加载公司关系图: {self._graph.number_of_nodes()} 个节点, {self._graph.number_of_edges()} 条边")

    def save(self):
        data = nx.node_link_data(self._graph)
        self._path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def add_company(self, name: str, **attributes):
        if self._graph.has_node(name):
            self._graph.nodes[name].update(attributes)
        else:
            self._graph.add_node(name, **attributes, created_at=time.time())

    def add_relation(self, source: str, target: str, relation_type: str, **attributes):
        self._graph.add_edge(source, target, type=relation_type, **attributes, created_at=time.time())

    def get_relations(self, company: str) -> list[dict]:
        if not self._graph.has_node(company):
            return []
        relations = []
        for neighbor in self._graph.neighbors(company):
            edge = self._graph[company][neighbor]
            relations.append({
                "target": neighbor,
                "relation": edge.get("type", "unknown"),
                "confidence": edge.get("confidence", 0.5),
            })
        return relations

    def find_common_connections(self, company_a: str, company_b: str) -> list[str]:
        """查找两家公司的共同关联"""
        neighbors_a = set(self._graph.neighbors(company_a)) if self._graph.has_node(company_a) else set()
        neighbors_b = set(self._graph.neighbors(company_b)) if self._graph.has_node(company_b) else set()
        return list(neighbors_a & neighbors_b)

    def get_related_companies(self, company: str, max_depth: int = 2) -> list[dict]:
        """获取 N 度关联公司"""
        if not self._graph.has_node(company):
            return []
        subgraph = nx.ego_graph(self._graph, company, radius=max_depth)
        return [
            {"name": node, **data}
            for node, data in subgraph.nodes(data=True)
            if node != company
        ]

    def find_clusters(self, min_size: int = 3) -> list[list[str]]:
        """通过弱连通分量发现公司群落"""
        undirected = self._graph.to_undirected()
        clusters = []
        for component in nx.connected_components(undirected):
            if len(component) >= min_size:
                clusters.append(sorted(component))
        return sorted(clusters, key=len, reverse=True)

    @property
    def stats(self) -> dict:
        return {
            "nodes": self._graph.number_of_nodes(),
            "edges": self._graph.number_of_edges(),
            "relation_types": list(set(
                d.get("type", "unknown") for _, _, d in self._graph.edges(data=True)
            )),
        }


class CompanyGraphTool(BaseTool):
    """
    公司关系图谱工具

    操作类型：
    - add_company: 添加公司节点
    - add_relation: 添加公司关系
    - get_relations: 查询公司关系
    - find_related: 查找 N 度关联公司
    - find_clusters: 发现公司群落
    - get_stats: 获取图谱统计
    """

    name = "company_graph"
    description = "管理公司之间的关联关系图谱，支持股东/子公司/供应商/竞争者等关系记录与查询"
    tool_type = ToolType.MEMORY

    def __init__(self, storage_path: str = "data/company_graph.json"):
        self._store = CompanyGraphStore(storage_path)

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["add_company", "add_relation", "get_relations", "find_related", "find_clusters", "get_stats"],
                    "description": "操作类型",
                },
                "company": {"type": "string", "description": "公司名称"},
                "target_company": {"type": "string", "description": "目标公司（用于添加关系）"},
                "relation_type": {
                    "type": "string",
                    "enum": RELATION_TYPES,
                    "description": "关系类型",
                },
                "max_depth": {"type": "integer", "description": "搜索深度", "default": 2},
                "attributes": {"type": "object", "description": "公司属性"},
            },
            "required": ["action"],
        }

    async def execute(self, action: str, **kwargs) -> ToolResult:
        try:
            if action == "add_company":
                return self._add_company(**kwargs)
            elif action == "add_relation":
                return self._add_relation(**kwargs)
            elif action == "get_relations":
                return self._get_relations(**kwargs)
            elif action == "find_related":
                return self._find_related(**kwargs)
            elif action == "find_clusters":
                return self._find_clusters(**kwargs)
            elif action == "get_stats":
                return self._get_stats()
            else:
                return ToolResult(success=False, error=f"未知操作: {action}")
        except Exception as e:
            logger.error(f"公司图谱操作失败: {e}")
            return ToolResult(success=False, error=str(e))

    def _add_company(self, company: str = None, attributes: dict = None, **kwargs) -> ToolResult:
        if not company:
            return ToolResult(success=False, error="缺少公司名称")
        self._store.add_company(company, **(attributes or {}))
        self._store.save()
        return ToolResult(success=True, data={"message": f"已添加公司: {company}"})

    def _add_relation(self, company: str = None, target_company: str = None, relation_type: str = None, **kwargs) -> ToolResult:
        if not company or not target_company or not relation_type:
            return ToolResult(success=False, error="缺少必要参数: company, target_company, relation_type")
        if relation_type not in RELATION_TYPES:
            return ToolResult(success=False, error=f"无效关系类型: {relation_type}")
        self._store.add_company(company)
        self._store.add_company(target_company)
        self._store.add_relation(company, target_company, relation_type)
        self._store.save()
        return ToolResult(success=True, data={"message": f"已添加关系: {company} → {target_company} ({relation_type})"})

    def _get_relations(self, company: str = None, **kwargs) -> ToolResult:
        if not company:
            return ToolResult(success=False, error="缺少公司名称")
        relations = self._store.get_relations(company)
        return ToolResult(success=True, data={"company": company, "relations": relations, "count": len(relations)})

    def _find_related(self, company: str = None, max_depth: int = 2, **kwargs) -> ToolResult:
        if not company:
            return ToolResult(success=False, error="缺少公司名称")
        companies = self._store.get_related_companies(company, max_depth)
        return ToolResult(success=True, data={"company": company, "related": companies, "count": len(companies)})

    def _find_clusters(self, **kwargs) -> ToolResult:
        clusters = self._store.find_clusters()
        return ToolResult(success=True, data={"clusters": clusters, "count": len(clusters)})

    def _get_stats(self) -> ToolResult:
        return ToolResult(success=True, data=self._store.stats)
