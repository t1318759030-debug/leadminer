"""
漏斗分析辅助函数
提供预测因子计算、趋势检测、队列分析、行动建议和行业统计
"""

from datetime import datetime, timedelta
from collections import defaultdict

from app.models.company import Company
from app.models.lead_stage import LeadStage
from app.models.contact import Contact
from app.models.follow_up import FollowUp
from app.services.common.capital_parser import calc_capital_score
from app.services.common.scoring import weighted_score
from app.utils import utcnow


STAGE_ORDER = ["new", "contacted", "interested", "quoted", "won", "lost"]
ACTIVE_STAGES = ["new", "contacted", "interested", "quoted", "won"]

STAGE_SCORES = {
    "new": 10, "contacted": 25, "interested": 50,
    "quoted": 70, "won": 100, "lost": 0,
}

FEATURE_WEIGHTS = {
    "stage_score": 0.25, "contact_score": 0.20, "capital_score": 0.10,
    "lead_score": 0.10, "follow_up_score": 0.15, "verification_score": 0.10,
    "recency_score": 0.10,
}

STAGE_STRATEGIES = {
    "new": "48小时内完成首次联系，确认需求真实性",
    "contacted": "深入挖掘痛点，找到关键决策者，安排产品演示",
    "interested": "提供定制化方案，邀请技术交流，加速报价流程",
    "quoted": "跟进决策进度，处理异议，提供限时优惠促进成交",
    "won": "做好交付准备，启动客户成功流程，挖掘复购机会",
}

RISK_SIGNALS = {
    "no_follow_up_7d": "超过7天无跟进记录，流失风险高",
    "stage_stuck_14d": "同一阶段停留超过14天，推进缓慢",
    "single_contact": "仅有一个联系人，决策链覆盖不足",
    "no_verified_contact": "无已验证联系人，信息可靠性存疑",
}

INDUSTRY_CONVERSION_BENCHMARKS = {
    "信息传输、软件和信息技术服务业": {"avg_conversion": 18.5, "avg_cycle_days": 45},
    "制造业": {"avg_conversion": 12.0, "avg_cycle_days": 60},
    "金融业": {"avg_conversion": 22.0, "avg_cycle_days": 35},
    "卫生和社会工作": {"avg_conversion": 15.0, "avg_cycle_days": 50},
    "教育": {"avg_conversion": 20.0, "avg_cycle_days": 40},
    "批发和零售业": {"avg_conversion": 10.0, "avg_cycle_days": 30},
    "建筑业": {"avg_conversion": 8.0, "avg_cycle_days": 70},
    "租赁和商务服务业": {"avg_conversion": 14.0, "avg_cycle_days": 55},
}


def calc_all_factors(db, company: Company, lead: LeadStage) -> dict:
    """计算所有预测因子得分（0-100）"""
    return {
        "stage_score": STAGE_SCORES.get(lead.stage, 0),
        "contact_score": calc_contact_score(db, company.id),
        "capital_score": calc_capital_score(company.registered_capital),
        "lead_score": min(lead.score or 0, 100),
        "follow_up_score": calc_follow_up_score(db, company.id),
        "verification_score": calc_verification_score(db, company.id),
        "recency_score": calc_recency_score(db, company.id),
    }


def calc_weighted_probability(factors: dict) -> float:
    """基于因子得分计算加权成交概率（0-100）"""
    factors_input = {k: (v / 100.0, FEATURE_WEIGHTS[k]) for k, v in factors.items()}
    return round(weighted_score(factors_input) * 100, 1)


def calc_confidence(factors: dict) -> float:
    """计算预测置信度（0-100），数据越充分置信度越高"""
    non_zero = sum(1 for v in factors.values() if v > 0)
    total = len(factors)
    coverage = non_zero / total if total > 0 else 0
    spread = max(factors.values()) - min(factors.values()) if factors else 0
    spread_factor = min(spread / 100, 1.0)
    return round((coverage * 0.7 + spread_factor * 0.3) * 100, 1)


def calc_contact_score(db, company_id: int) -> float:
    """计算联系人质量得分（0-100）"""
    contacts = db.query(Contact).filter(Contact.company_id == company_id).all()
    if not contacts:
        return 0
    score = 0
    for ct in contacts:
        ct_score = 20
        if ct.phone:
            ct_score += 20
        if ct.email:
            ct_score += 20
        if ct.is_verified:
            ct_score += 20
        if ct.is_primary:
            ct_score += 20
        score = max(score, ct_score)
    return min(score, 100)


def calc_follow_up_score(db, company_id: int) -> float:
    """计算跟进活跃度得分（0-100）"""
    follow_ups = db.query(FollowUp).filter(FollowUp.company_id == company_id).all()
    if not follow_ups:
        return 0
    count_score = min(len(follow_ups) * 15, 50)
    recent = [f for f in follow_ups if f.created_at and f.created_at >= utcnow() - timedelta(days=7)]
    recency_score = min(len(recent) * 25, 50)
    return min(count_score + recency_score, 100)


def calc_verification_score(db, company_id: int) -> float:
    """计算验证状态得分（0-100）"""
    contacts = db.query(Contact).filter(Contact.company_id == company_id).all()
    if not contacts:
        return 0
    verified = sum(1 for c in contacts if c.is_verified)
    primary_verified = sum(1 for c in contacts if c.is_primary and c.is_verified)
    base = min(verified * 25, 60)
    bonus = 40 if primary_verified > 0 else 0
    return min(base + bonus, 100)


def calc_recency_score(db, company_id: int) -> float:
    """计算最近跟进时效得分（0-100）"""
    latest = db.query(FollowUp).filter(
        FollowUp.company_id == company_id
    ).order_by(FollowUp.created_at.desc()).first()
    if not latest or not latest.created_at:
        return 0
    days_ago = (utcnow() - latest.created_at).days
    if days_ago <= 1:
        return 100
    if days_ago <= 3:
        return 80
    if days_ago <= 7:
        return 50
    if days_ago <= 14:
        return 25
    return 10


def detect_trend_direction(trend_data: list) -> str:
    """检测趋势方向，返回 rising/falling/stable"""
    if len(trend_data) < 3:
        return "stable"
    recent = trend_data[-7:] if len(trend_data) >= 7 else trend_data
    mid = len(recent) // 2
    avg_first = sum(d["total_active"] for d in recent[:mid]) / mid if mid else 0
    avg_second = sum(d["total_active"] for d in recent[mid:]) / (len(recent) - mid) if len(recent) > mid else 0
    if avg_first == 0:
        return "stable"
    change = (avg_second - avg_first) / avg_first * 100
    if change > 10:
        return "rising"
    if change < -10:
        return "falling"
    return "stable"


def calc_daily_avg(trend_data: list, stage: str, days: int) -> float:
    """计算日均指定阶段数量"""
    total = sum(d["stages"].get(stage, 0) for d in trend_data)
    return round(total / days, 1) if days > 0 else 0


def calc_wow_change(trend_data: list) -> float:
    """计算周环比变化率百分比"""
    if len(trend_data) < 14:
        return 0.0
    this_total = sum(d["total_active"] for d in trend_data[-7:])
    last_total = sum(d["total_active"] for d in trend_data[-14:-7])
    if last_total == 0:
        return 0.0
    return round((this_total - last_total) / last_total * 100, 1)


def group_leads_by_cohort(leads: list, period: str) -> dict:
    """按周期（weekly/monthly）将线索分组"""
    cohorts = defaultdict(list)
    for lead in leads:
        if not lead.created_at:
            continue
        if period == "weekly":
            iso = lead.created_at.isocalendar()
            key = f"{iso[0]}-W{iso[1]:02d}"
        else:
            key = lead.created_at.strftime("%Y-%m")
        cohorts[key].append(lead)
    return cohorts


def calc_cohort_stats(cohort_key: str, cohort_leads: list) -> dict:
    """计算单个队列的统计"""
    counts = {s: 0 for s in STAGE_ORDER}
    for lead in cohort_leads:
        if lead.stage in counts:
            counts[lead.stage] += 1
    total = sum(counts[s] for s in ACTIVE_STAGES)
    won = counts["won"]
    conv_rate = round(won / total * 100, 1) if total > 0 else 0
    stage_rates = {}
    for i in range(len(ACTIVE_STAGES) - 1):
        from_s = ACTIVE_STAGES[i]
        to_s = ACTIVE_STAGES[i + 1]
        from_c = counts[from_s]
        to_c = sum(counts[ACTIVE_STAGES[j]] for j in range(i + 1, len(ACTIVE_STAGES)))
        stage_rates[f"{from_s}_to_{to_s}"] = round(to_c / from_c * 100, 1) if from_c > 0 else 0
    return {
        "cohort": cohort_key,
        "total_leads": total,
        "stage_counts": counts,
        "conversion_rate": conv_rate,
        "stage_conversion_rates": stage_rates,
    }


def find_best_worst_cohorts(cohort_stats: list) -> tuple:
    """找出最佳和最差队列"""
    if not cohort_stats:
        return None, None
    valid = [c for c in cohort_stats if c["total_leads"] >= 2]
    if not valid:
        return None, None
    return max(valid, key=lambda c: c["conversion_rate"]), min(valid, key=lambda c: c["conversion_rate"])


def build_priority_actions(db, company_id: int, lead: LeadStage) -> list:
    """构建优先行动列表"""
    actions = []
    follow_ups = db.query(FollowUp).filter(FollowUp.company_id == company_id).all()
    contacts = db.query(Contact).filter(Contact.company_id == company_id).all()
    if not follow_ups:
        actions.append({"action": "立即首次跟进", "reason": "尚无跟进记录", "urgency": "high"})
    elif not any(f.created_at and f.created_at >= utcnow() - timedelta(days=3) for f in follow_ups):
        actions.append({"action": "尽快安排跟进", "reason": "近3天无跟进", "urgency": "high"})
    stage_actions = {
        "new": {"action": "电话联系确认需求", "reason": "新线索需快速响应", "urgency": "high"},
        "contacted": {"action": "安排产品演示或面谈", "reason": "推进到有意向阶段", "urgency": "medium"},
        "interested": {"action": "提供定制化报价方案", "reason": "把握意向窗口期", "urgency": "high"},
        "quoted": {"action": "跟进决策进度并处理异议", "reason": "缩短决策周期", "urgency": "high"},
    }
    if lead.stage in stage_actions:
        actions.append(stage_actions[lead.stage])
    if len(contacts) <= 1:
        actions.append({"action": "拓展联系人网络", "reason": "当前联系人不足", "urgency": "medium"})
    return actions[:3]


def detect_risks(db, company_id: int, lead: LeadStage) -> list:
    """检测风险信号"""
    risks = []
    follow_ups = db.query(FollowUp).filter(FollowUp.company_id == company_id).all()
    contacts = db.query(Contact).filter(Contact.company_id == company_id).all()
    if not any(f.created_at and f.created_at >= utcnow() - timedelta(days=7) for f in follow_ups):
        risks.append(RISK_SIGNALS["no_follow_up_7d"])
    if lead.updated_at and (utcnow() - lead.updated_at).days > 14 and lead.stage not in ("won", "lost"):
        risks.append(RISK_SIGNALS["stage_stuck_14d"])
    if len(contacts) <= 1:
        risks.append(RISK_SIGNALS["single_contact"])
    if not any(c.is_verified for c in contacts):
        risks.append(RISK_SIGNALS["no_verified_contact"])
    return risks


def suggest_time_window(lead: LeadStage) -> dict:
    """建议跟进时间窗口"""
    windows = {
        "new": {"best_time": "24小时内", "max_delay": "48小时", "reason": "新线索响应速度决定转化率"},
        "contacted": {"best_time": "3天内", "max_delay": "7天", "reason": "保持沟通热度"},
        "interested": {"best_time": "2天内", "max_delay": "5天", "reason": "意向窗口期短暂"},
        "quoted": {"best_time": "1天内", "max_delay": "3天", "reason": "报价后需快速跟进决策"},
        "won": {"best_time": "7天内", "max_delay": "14天", "reason": "成交后启动交付流程"},
    }
    return windows.get(lead.stage, {"best_time": "3天内", "max_delay": "7天", "reason": "保持定期跟进"})


def calc_industry_stats(leads: list) -> dict:
    """计算一组线索的行业统计"""
    if not leads:
        return {"total": 0, "won": 0, "conversion_rate": 0, "stage_distribution": {}}
    counts = {s: 0 for s in STAGE_ORDER}
    for lead in leads:
        if lead.stage in counts:
            counts[lead.stage] += 1
    total = sum(counts[s] for s in ACTIVE_STAGES)
    won = counts["won"]
    conv = round(won / total * 100, 1) if total > 0 else 0
    return {"total": total, "won": won, "conversion_rate": conv, "stage_distribution": counts}
