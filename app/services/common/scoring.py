"""通用评分工具

提供归一化、加权评分和多样性惩罚等评分原语，
供 recommendation.py、funnel_analytics.py 等模块复用。
"""

from loguru import logger


def normalize_score(value: float, min_val: float, max_val: float) -> float:
    """将数值归一化到 0-1 区间

    当 min_val == max_val 时返回 0.5（避免除零）。

    Args:
        value: 原始值
        min_val: 最小值
        max_val: 最大值

    Returns:
        0-1 的归一化分数
    """
    if max_val == min_val:
        return 0.5

    clamped = max(min_val, min(value, max_val))
    return (clamped - min_val) / (max_val - min_val)


def weighted_score(factors: dict[str, tuple[float, float]]) -> float:
    """加权评分

    将多个维度的分数按权重加权求和。

    Args:
        factors: 维度名称到 (分数, 权重) 的映射
                 分数范围不限，权重应为正数
                 示例: {"industry": (0.8, 0.3), "capital": (0.5, 0.2)}

    Returns:
        加权总分（0-1 范围取决于输入分数范围）
    """
    if not factors:
        return 0.0

    total_weight = sum(w for _, w in factors.values())
    if total_weight <= 0:
        logger.warning("weighted_score: 权重总和 ≤ 0，返回 0.0")
        return 0.0

    weighted_sum = sum(score * weight for score, weight in factors.values())
    return weighted_sum / total_weight


def diversity_penalty(
    scores: list[dict],
    key: str,
    threshold: float = 0.9,
) -> list[float]:
    """多样性惩罚：对相似结果降权

    遍历已排序的结果列表，当某项与前面某项在指定 key 上的
    值相似度超过阈值时，施加惩罚系数。

    Args:
        scores: 结果字典列表，每项含 key 指定的字段
        key: 用于比较相似度的字段名（字符串类型）
        threshold: 相似度阈值，超过此值触发惩罚，默认 0.9

    Returns:
        与 scores 等长的惩罚系数列表（1.0 表示无惩罚，<1.0 表示降权）
    """
    if not scores:
        return []

    if len(scores) == 1:
        return [1.0]

    penalties: list[float] = [1.0]

    for i in range(1, len(scores)):
        current_val = str(scores[i].get(key, ""))
        penalty = 1.0

        for j in range(i):
            prev_val = str(scores[j].get(key, ""))
            sim = _string_similarity(current_val, prev_val)

            if sim > threshold:
                penalty = min(penalty, 1.0 - (sim - threshold) / (1.0 - threshold + 1e-9) * 0.5)

        penalties.append(penalty)

    return penalties


def _string_similarity(a: str, b: str) -> float:
    """计算两个字符串的简单相似度（字符级 Jaccard）

    Args:
        a: 字符串 A
        b: 字符串 B

    Returns:
        0-1 的相似度
    """
    if not a or not b:
        return 0.0
    set_a = set(a)
    set_b = set(b)
    intersection = set_a & set_b
    union = set_a | set_b
    return len(intersection) / len(union) if union else 0.0
