"""变更分析工具

提供变更显著性评分和语义级 diff 分析，
供 change_monitor.py 复用。
"""

from app.services.common.capital_parser import parse_capital
from app.services.common.scope_analyzer import extract_scope_keywords

FIELD_SIGNIFICANCE: dict[str, float] = {
    "status": 1.0,
    "legal_person": 0.8,
    "registered_capital": 0.7,
    "business_scope": 0.6,
    "address": 0.3,
}

CRITICAL_STATUS_CHANGES = {"注销", "吊销", "撤销", "停业"}


def calc_change_significance(field_name: str, old_value: str, new_value: str) -> float:
    """计算变更显著性（0-1）

    综合字段重要性权重和值变化幅度。

    Args:
        field_name: 字段名
        old_value: 旧值
        new_value: 新值

    Returns:
        显著性分数 0-1
    """
    base_weight = FIELD_SIGNIFICANCE.get(field_name, 0.3)
    magnitude = calc_magnitude(field_name, old_value, new_value)
    return min(1.0, base_weight * (0.5 + 0.5 * magnitude))


def calc_magnitude(field_name: str, old_value: str, new_value: str) -> float:
    """计算值变化幅度

    Args:
        field_name: 字段名
        old_value: 旧值
        new_value: 新值

    Returns:
        变化幅度 0-1
    """
    if field_name == "registered_capital":
        return capital_magnitude(old_value, new_value)
    if field_name == "status":
        return 1.0 if new_value in CRITICAL_STATUS_CHANGES else 0.5
    if field_name == "business_scope":
        return scope_magnitude(old_value, new_value)
    return 0.5


def capital_magnitude(old_value: str, new_value: str) -> float:
    """计算注册资本变化幅度

    Args:
        old_value: 旧资本字符串
        new_value: 新资本字符串

    Returns:
        变化幅度 0-1
    """
    old_cap = parse_capital(old_value)
    new_cap = parse_capital(new_value)
    if old_cap <= 0:
        return 0.8
    ratio = abs(new_cap - old_cap) / old_cap
    return min(1.0, ratio)


def scope_magnitude(old_value: str, new_value: str) -> float:
    """计算经营范围变化幅度

    Args:
        old_value: 旧经营范围
        new_value: 新经营范围

    Returns:
        变化幅度 0-1
    """
    old_kw = set(extract_scope_keywords(old_value))
    new_kw = set(extract_scope_keywords(new_value))
    if not old_kw and not new_kw:
        return 0.0
    union = old_kw | new_kw
    diff = old_kw ^ new_kw
    return len(diff) / len(union) if union else 0.0


def semantic_diff(field_name: str, old_value: str, new_value: str) -> dict:
    """语义级变更分析

    Args:
        field_name: 字段名
        old_value: 旧值
        new_value: 新值

    Returns:
        语义分析详情
    """
    if field_name == "status":
        return semantic_status(old_value, new_value)
    if field_name == "registered_capital":
        return semantic_capital(old_value, new_value)
    if field_name == "business_scope":
        return semantic_scope(old_value, new_value)
    return {"type": "text_change", "old": old_value, "new": new_value}


def semantic_status(old_value: str, new_value: str) -> dict:
    """经营状态语义分析

    Args:
        old_value: 旧状态
        new_value: 新状态

    Returns:
        语义详情
    """
    is_critical = new_value in CRITICAL_STATUS_CHANGES
    return {
        "type": "status_change",
        "is_critical": is_critical,
        "old_status": old_value,
        "new_status": new_value,
        "alert_level": "critical" if is_critical else "normal",
    }


def semantic_capital(old_value: str, new_value: str) -> dict:
    """注册资本语义分析

    Args:
        old_value: 旧资本
        new_value: 新资本

    Returns:
        语义详情
    """
    old_cap = parse_capital(old_value)
    new_cap = parse_capital(new_value)
    direction = "increase" if new_cap > old_cap else "decrease"
    ratio = abs(new_cap - old_cap) / old_cap if old_cap > 0 else 0.0
    return {
        "type": "capital_change",
        "direction": direction,
        "change_ratio": round(ratio, 4),
        "old_wan": old_cap,
        "new_wan": new_cap,
    }


def semantic_scope(old_value: str, new_value: str) -> dict:
    """经营范围语义分析

    Args:
        old_value: 旧经营范围
        new_value: 新经营范围

    Returns:
        语义详情
    """
    old_kw = set(extract_scope_keywords(old_value))
    new_kw = set(extract_scope_keywords(new_value))
    added = new_kw - old_kw
    removed = old_kw - new_kw
    return {
        "type": "scope_change",
        "added_keywords": sorted(added),
        "removed_keywords": sorted(removed),
        "added_count": len(added),
        "removed_count": len(removed),
    }
