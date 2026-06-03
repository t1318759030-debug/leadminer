"""经营范围分析工具

整合 recommendation.py 和 competitive_intel.py 中的关键词提取和相似度计算，
新增痛点提取功能。
"""

import re
from loguru import logger

PAIN_POINT_PATTERNS: dict[str, list[str]] = {
    "科技组": [
        "数据安全", "系统稳定性", "技术选型", "人才招聘", "知识产权保护",
        "研发效率", "运维成本", "技术债务", "产品迭代",
    ],
    "制造组": [
        "原材料成本", "供应链稳定性", "质量控制", "产能瓶颈", "设备维护",
        "库存管理", "环保合规", "生产效率",
    ],
    "金融组": [
        "风控合规", "数据安全", "客户获取", "监管变化", "技术升级",
        "反欺诈", "资金成本",
    ],
    "医疗组": [
        "合规审批", "研发周期", "人才短缺", "质量控制", "成本控制",
        "供应链管理", "知识产权",
    ],
    "教育组": [
        "获客成本", "师资管理", "课程开发", "政策合规", "学员留存",
        "品牌建设",
    ],
    "贸易组": [
        "物流成本", "汇率风险", "库存积压", "客户获取", "供应链管理",
        "合规风险",
    ],
    "服务组": [
        "客户获取", "人才招聘", "成本控制", "品牌建设", "数字化转型",
        "服务标准化",
    ],
    "农业组": [
        "自然灾害", "市场价格波动", "技术升级", "渠道建设", "政策变化",
    ],
}

_SCOPE_SEPARATORS = re.compile(r"[；;、，,\s]+")


def extract_scope_keywords(scope: str | None, min_length: int = 2) -> list[str]:
    """从经营范围提取关键词

    按中文标点符号拆分，过滤过短片段。

    Args:
        scope: 经营范围原始文本
        min_length: 关键词最小长度，默认 2

    Returns:
        关键词列表
    """
    if not scope or not scope.strip():
        return []

    parts = _SCOPE_SEPARATORS.split(scope.strip())
    return [p.strip() for p in parts if p.strip() and len(p.strip()) >= min_length]


def scope_similarity_jaccard(scope_a: str | None, scope_b: str | None) -> float:
    """计算两个经营范围的 Jaccard 相似度

    Jaccard = |A ∩ B| / |A ∪ B|

    Args:
        scope_a: 经营范围 A
        scope_b: 经营范围 B

    Returns:
        0-1 的相似度分数
    """
    ka = set(extract_scope_keywords(scope_a))
    kb = set(extract_scope_keywords(scope_b))

    if not ka or not kb:
        return 0.0

    intersection = ka & kb
    if intersection:
        return len(intersection) / len(ka | kb)

    partial = sum(1 for t in ka if any(t in c or c in t for c in kb))
    total = len(ka | kb)
    return partial / total if total > 0 else 0.0


def extract_pain_points(business_scope: str, industry: str = "") -> list[str]:
    """从经营范围提取潜在痛点

    根据行业分组匹配痛点关键词模式，同时从经营范围文本中
    识别常见痛点信号词。

    Args:
        business_scope: 经营范围文本
        industry: 行业名称（用于匹配行业分组）

    Returns:
        去重后的痛点列表
    """
    if not business_scope or not business_scope.strip():
        return []

    from app.services.common.industry_taxonomy import get_industry_group

    pain_points: list[str] = []
    scope_text = business_scope.strip()

    group = get_industry_group(industry) if industry else None
    if group and group in PAIN_POINT_PATTERNS:
        pain_points.extend(PAIN_POINT_PATTERNS[group])

    scope_signals = _extract_scope_signals(scope_text)
    pain_points.extend(scope_signals)

    seen: set[str] = set()
    unique: list[str] = []
    for pp in pain_points:
        if pp not in seen:
            seen.add(pp)
            unique.append(pp)

    return unique


def _extract_scope_signals(scope_text: str) -> list[str]:
    """从经营范围文本中识别痛点信号词

    Args:
        scope_text: 经营范围文本

    Returns:
        信号词列表
    """
    signals: list[str] = []

    signal_keywords = {
        "外包": "成本控制",
        "代理": "渠道依赖",
        "经销": "渠道依赖",
        "进出口": "汇率风险",
        "加工": "产能瓶颈",
        "租赁": "资产成本",
        "咨询": "服务标准化",
        "培训": "人才需求",
    }

    for keyword, pain in signal_keywords.items():
        if keyword in scope_text:
            signals.append(pain)

    return signals
