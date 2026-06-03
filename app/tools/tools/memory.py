"""
向量记忆工具
借鉴 PentAGI 的 memory.go 设计

功能：
- 存储搜索经验到向量数据库
- 语义相似度搜索历史经验
- 避免重复搜索相同企业
- 积累行业认知
"""

import hashlib
import json
from pathlib import Path
from typing import Optional
from loguru import logger

import numpy as np

from app.tools.base import BaseTool, ToolResult, ToolType


class VectorMemoryTool(BaseTool):
    """
    轻量级向量记忆工具

    参考 PentAGI 的 memory.go：
    - 存储/搜索语义向量
    - 支持相似度搜索
    - 本地 SQLite 存储（不依赖 pgvector）

    使用 numpy 实现简单余弦相似度，无需外部向量数据库。
    适合中小型数据量场景。
    """

    name = "vector_memory"
    description = "在长期记忆中存储和搜索企业信息。支持语义相似度搜索，可以找出之前搜索过的类似企业，避免重复工作，积累行业认知。"
    tool_type = ToolType.MEMORY

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["store", "search"],
                    "description": "操作类型：store=存储, search=搜索",
                },
                "text": {"type": "string", "description": "要存储或搜索的文本"},
                "metadata": {"type": "object", "description": "附加元数据（存储时）"},
                "threshold": {"type": "number", "description": "相似度阈值（搜索时）", "default": 0.7},
                "limit": {"type": "integer", "description": "返回结果数量", "default": 5},
            },
            "required": ["action", "text"],
        }

    def __init__(self, db_path: str = "memory.db"):
        self.db_path = Path(db_path)
        self._vectors: list[dict] = []
        self._load()

    async def execute(
        self,
        action: str,
        text: str,
        metadata: Optional[dict] = None,
        threshold: float = 0.7,
        limit: int = 5,
        **kwargs,
    ) -> ToolResult:
        """执行记忆操作"""
        try:
            if action == "store":
                return await self._store(text, metadata or {})
            elif action == "search":
                return await self._search(text, threshold, limit)
            else:
                return ToolResult(success=False, error=f"未知操作: {action}")
        except Exception as e:
            logger.error(f"记忆操作失败: {e}")
            return ToolResult(success=False, error=str(e))

    async def _store(self, text: str, metadata: dict) -> ToolResult:
        """存储文本到记忆"""
        # 生成向量（使用简单哈希+特征提取）
        vector = self._text_to_vector(text)
        doc_id = hashlib.sha256(text.encode()).hexdigest()[:12]

        # 检查是否已存在
        for doc in self._vectors:
            if doc["id"] == doc_id:
                return ToolResult(
                    success=True,
                    data={"id": doc_id, "status": "already_exists", "message": "内容已存在于记忆中"},
                )

        entry = {
            "id": doc_id,
            "text": text,
            "vector": vector.tolist(),
            "metadata": metadata,
        }
        self._vectors.append(entry)
        self._save()

        return ToolResult(
            success=True,
            data={"id": doc_id, "status": "stored", "message": f"已存储到记忆，当前记忆总数: {len(self._vectors)}"},
        )

    async def _search(self, query: str, threshold: float, limit: int) -> ToolResult:
        """语义搜索记忆"""
        if not self._vectors:
            return ToolResult(
                success=True,
                data={"query": query, "results": [], "count": 0, "message": "记忆中无内容"},
            )

        query_vector = self._text_to_vector(query)

        results = []
        for doc in self._vectors:
            doc_vector = np.array(doc["vector"])
            similarity = _cosine_similarity(query_vector, doc_vector)

            if similarity >= threshold:
                results.append({
                    "id": doc["id"],
                    "text": doc["text"],
                    "similarity": float(similarity),
                    "metadata": doc.get("metadata", {}),
                })

        # 按相似度降序
        results.sort(key=lambda x: x["similarity"], reverse=True)
        results = results[:limit]

        return ToolResult(
            success=True,
            data={
                "query": query,
                "results": results,
                "count": len(results),
                "total_memories": len(self._vectors),
            },
        )

    @staticmethod
    def _text_to_vector(text: str, dim: int = 128) -> np.ndarray:
        """
        将文本转换为向量（轻量级实现）
        使用字符 n-gram + TF 哈希，无需外部 embedding 模型
        适合企业名和描述的相似度匹配
        """
        # 字符级 3-gram 特征
        n = 3
        grams = [text[i:i+n].lower() for i in range(len(text) - n + 1)]

        # 哈希到固定维度
        vector = np.zeros(dim, dtype=np.float32)
        for gram in grams:
            idx = hash(gram) % dim
            vector[idx] += 1

        # L2 归一化
        norm = np.linalg.norm(vector)
        if norm > 0:
            vector = vector / norm

        return vector

    def _save(self):
        """保存记忆到本地文件"""
        try:
            with open(self.db_path, "w", encoding="utf-8") as f:
                json.dump(self._vectors, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存记忆失败: {e}")

    def _load(self):
        """从本地文件加载记忆"""
        if self.db_path.exists():
            try:
                with open(self.db_path, "r", encoding="utf-8") as f:
                    self._vectors = json.load(f)
                logger.info(f"已加载 {len(self._vectors)} 条记忆")
            except Exception as e:
                logger.error(f"加载记忆失败: {e}")
                self._vectors = []


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """计算余弦相似度"""
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


# 全局实例
vector_memory = VectorMemoryTool()
