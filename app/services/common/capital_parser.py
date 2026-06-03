"""统一注册资本解析

整合 recommendation.py、competitive_intel.py、funnel_analytics.py、industry_insight.py
中的重复解析逻辑，支持多种格式和汇率转换。
"""

import re
from loguru import logger

CURRENCY_RATES: dict[str, float] = {
    "美元": 7.0,
    "欧元": 7.8,
    "港币": 0.9,
    "日元": 0.05,
    "英镑": 9.0,
}

CAPITAL_THRESHOLDS: list[tuple[float, float]] = [
    (50000, 100),
    (10000, 80),
    (5000, 60),
    (1000, 50),
    (500, 40),
]


def parse_capital(capital_str: str | None) -> float:
    """解析注册资本字符串为万元数值

    支持格式：
    - "1000万人民币" → 1000.0
    - "1亿人民币" → 10000.0
    - "500万美元" → 3500.0（按汇率转换）
    - "200万元人民币" → 200.0
    - "3亿日元" → 1500.0（按汇率转换）

    Args:
        capital_str: 注册资本原始字符串

    Returns:
        万元为单位的数值，解析失败返回 0.0
    """
    if not capital_str or not capital_str.strip():
        return 0.0

    capital_str = capital_str.strip()

    yi_match = re.match(r"([\d.]+)\s*亿(.*)", capital_str)
    if yi_match:
        try:
            amount = float(yi_match.group(1))
        except ValueError:
            logger.debug(f"注册资本数值解析失败: {yi_match.group(1)}")
            return 0.0
        unit = yi_match.group(2)
        for currency, rate in CURRENCY_RATES.items():
            if currency in unit:
                return amount * 10000 * rate
        return amount * 10000

    wan_match = re.match(r"([\d.]+)\s*万(.*)", capital_str)
    if wan_match:
        try:
            amount = float(wan_match.group(1))
        except ValueError:
            logger.debug(f"注册资本数值解析失败: {wan_match.group(1)}")
            return 0.0
        unit = wan_match.group(2)
        for currency, rate in CURRENCY_RATES.items():
            if currency in unit:
                return amount * rate
        return amount

    yuan_match = re.match(r"([\d.]+)\s*元(.*)", capital_str)
    if yuan_match:
        try:
            amount = float(yuan_match.group(1))
        except ValueError:
            logger.debug(f"注册资本数值解析失败: {yuan_match.group(1)}")
            return 0.0
        unit = yuan_match.group(2)
        for currency, rate in CURRENCY_RATES.items():
            if currency in unit:
                return amount * rate / 10000.0
        return amount / 10000.0

    pure_num = re.search(r"([\d.]+)", capital_str)
    if pure_num:
        try:
            return float(pure_num.group(1))
        except ValueError:
            logger.debug(f"注册资本数值解析失败: {pure_num.group(1)}")
            return 0.0

    return 0.0


def format_capital(wan_value: float) -> str:
    """将万元数值格式化为可读字符串

    Args:
        wan_value: 万元为单位的数值

    Returns:
        格式化后的字符串，如 "1.5亿人民币"、"800万人民币"
    """
    if wan_value <= 0:
        return "未知"

    if wan_value >= 10000:
        return f"{wan_value / 10000:.1f}亿人民币"

    return f"{wan_value:.0f}万人民币"


def calc_capital_score(capital: str | None) -> float:
    """计算注册资本得分（0-100）

    评分规则：
    - ≥5亿 → 100
    - ≥1亿 → 80
    - ≥5000万 → 60
    - ≥1000万 → 50
    - ≥500万 → 40
    - <500万或无数据 → 30

    Args:
        capital: 注册资本原始字符串

    Returns:
        0-100 的得分
    """
    if not capital:
        return 30

    value = parse_capital(capital)
    if value <= 0:
        return 30

    for threshold, score in CAPITAL_THRESHOLDS:
        if value >= threshold:
            return score

    return 30
