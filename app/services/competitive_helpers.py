"""竞争情报工具函数：JSON验证、象限分类、置信度分级、数据转换、SWOT降级、定位计算"""

import json
from loguru import logger

from app.services.common.capital_parser import parse_capital, format_capital
from app.services.common.scope_analyzer import extract_scope_keywords, scope_similarity_jaccard
from app.services.common.industry_taxonomy import INDUSTRY_GROUPS
from app.services.common.company_utils import company_to_dict


def validate_llm_json(raw: str, required_keys: list) -> dict | None:
    """验证 LLM 返回的 JSON，提取花括号内内容并校验必需键"""
    try:
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start == -1 or end == 0:
            logger.warning("LLM 返回中未找到 JSON 对象")
            return None
        data = json.loads(raw[start:end])
        for key in required_keys:
            if key not in data:
                logger.warning(f"LLM JSON 缺少必需键: {key}")
                return None
            if not isinstance(data[key], list):
                data[key] = []
            else:
                data[key] = _validate_list_items(data[key], key)
        return data
    except json.JSONDecodeError as e:
        logger.warning(f"LLM JSON 解析失败: {e}")
        return None


def _validate_list_items(items: list, key: str) -> list:
    """校验列表中的 dict 元素是否包含 name 字段"""
    valid = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if "name" not in item:
            logger.debug(f"LLM JSON 列表 '{key}' 中元素缺少 name 字段，已跳过")
            continue
        valid.append(item)
    return valid


def classify_quadrant(market_power: float, differentiation: float) -> str:
    """根据市场力量和差异化程度分类象限"""
    if market_power >= 60 and differentiation >= 60:
        return "领导者"
    if market_power >= 60:
        return "挑战者"
    if differentiation >= 60:
        return "利基者"
    return "追随者"


def confidence_level(confidence: float) -> str:
    """将置信度数值转为分级标签"""
    if confidence >= 0.7:
        return "高"
    if confidence >= 0.4:
        return "中"
    return "低"


def calc_region_distribution(companies: list) -> dict:
    """计算地区分布（Top 10）"""
    dist: dict[str, int] = {}
    for c in companies:
        region = c.province or c.city or "未知"
        dist[region] = dist.get(region, 0) + 1
    return dict(sorted(dist.items(), key=lambda x: x[1], reverse=True)[:10])


def calc_market_concentration(companies: list, capital_parser) -> dict:
    """计算市场集中度 CR4"""
    if not companies:
        return {"cr4": 0, "description": "无数据"}
    capitals = [capital_parser(c.registered_capital) for c in companies]
    total_cap = sum(capitals)
    if total_cap == 0:
        return {"cr4": 0, "description": "无注册资本数据"}
    top4_cap = sum(sorted(capitals, reverse=True)[:4])
    cr4 = round(top4_cap / total_cap * 100, 1)
    desc = "高度集中" if cr4 >= 75 else "中度集中" if cr4 >= 50 else "低度集中" if cr4 >= 25 else "竞争分散"
    return {"cr4": cr4, "description": desc}


def build_competitor_analysis(company_name: str, competitors: list) -> str:
    """生成竞品分析文本"""
    if not competitors:
        return f"{company_name} 在当前数据库中未发现明显竞争对手。"
    names = ", ".join(c.get("name", "") for c in competitors if isinstance(c, dict))
    return f"{company_name} 的主要竞争对手包括: {names}。建议关注其市场动态和产品差异化策略。"


def flatten_supply_chain_data(data: dict) -> list:
    """将 LLM 返回的上下游结构展平为关系列表"""
    type_map = {"upstream": "supplier", "downstream": "customer", "partners": "partner"}
    relations = []
    for key, rel_type in type_map.items():
        for item in data.get(key, []):
            if not isinstance(item, dict) or "name" not in item:
                continue
            conf = item.get("confidence", 0.5)
            relations.append({
                "name": item["name"], "relation_type": rel_type,
                "confidence": conf, "confidence_level": confidence_level(conf),
                "reason": item.get("reason", ""),
            })
    return relations


def infer_relation_semantic(
    target_scope: str, candidate_scope: str,
    upstream_kw: list, downstream_kw: list, production_kw: list,
) -> tuple[str | None, float]:
    """推断供应链关系类型及置信度"""
    if any(kw in candidate_scope for kw in upstream_kw) and any(kw in target_scope for kw in production_kw):
        return "supplier", 0.7
    if any(kw in target_scope for kw in downstream_kw) and any(kw in candidate_scope for kw in production_kw):
        return "customer", 0.7
    sim = scope_similarity_jaccard(target_scope, candidate_scope)
    if sim > 0.4:
        return "competitor", min(sim, 0.9)
    if sim > 0.2:
        return "partner", sim
    return None, 0.0


def fallback_swot(company, peers: list, pain_points: list) -> dict:
    """SWOT 降级方案：基于数据规则推断"""
    strengths, weaknesses, opportunities, threats = [], [], [], []
    cap = parse_capital(company.registered_capital)
    peer_caps = [parse_capital(p.registered_capital) for p in peers] if peers else []
    avg_cap = sum(peer_caps) / len(peer_caps) if peer_caps else 0

    if cap > avg_cap * 1.5:
        strengths.append(f"注册资本 {format_capital(cap)}，高于行业平均")
    elif cap < avg_cap * 0.5:
        weaknesses.append(f"注册资本 {format_capital(cap)}，低于行业平均")

    scope_count = len(extract_scope_keywords(company.business_scope))
    if scope_count > 10:
        strengths.append(f"经营范围广泛（{scope_count}个业务方向）")
    elif scope_count <= 3:
        weaknesses.append("经营范围较窄，业务集中度高")

    if pain_points:
        threats.extend(pain_points[:3])
    if company.province:
        same_region = sum(1 for p in peers if p.province == company.province)
        if same_region > 5:
            threats.append(f"本地竞争激烈（{same_region}家同省竞品）")
        else:
            opportunities.append("本地竞争较少，有区域优势")
    opportunities.append("可通过差异化定位获取市场份额")

    return {
        "strengths": strengths[:5], "weaknesses": weaknesses[:5],
        "opportunities": opportunities[:5], "threats": threats[:5],
    }


def calc_positioning_dimensions(company, peers: list) -> dict:
    """计算竞争定位四维度百分位值"""
    all_peers = list(peers) + [company]
    capital_values = [parse_capital(c.registered_capital) for c in all_peers]
    max_cap = max(capital_values) if capital_values else 1
    company_cap = parse_capital(company.registered_capital)
    capital_pct = round(company_cap / max_cap * 100, 1) if max_cap > 0 else 0

    scope_kw_count = len(extract_scope_keywords(company.business_scope))
    max_scope = max(len(extract_scope_keywords(c.business_scope)) for c in all_peers) or 1
    scope_pct = round(scope_kw_count / max_scope * 100, 1)

    provinces = {company.province} if company.province else set()
    geo_pct = min(len(provinces) * 25, 100)

    rank = sum(1 for cv in capital_values if cv > company_cap) + 1
    total = len(all_peers)
    industry_pct = round((1 - (rank - 1) / total) * 100, 1) if total > 1 else 100

    return {
        "capital_strength": {"value": capital_pct, "label": "资本实力"},
        "business_breadth": {"value": scope_pct, "label": "业务广度"},
        "geographic_coverage": {"value": geo_pct, "label": "地域覆盖"},
        "industry_position": {"value": industry_pct, "label": "行业地位"},
    }
