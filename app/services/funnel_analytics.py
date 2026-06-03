"""
销售漏斗分析服务
提供漏斗统计、转化率、瓶颈分析、成交概率预测、时序趋势、队列分析、行动建议和行业基准
"""

from datetime import datetime, timedelta
from collections import defaultdict

from loguru import logger

from app.database import SessionLocal
from app.models.company import Company
from app.models.lead_stage import LeadStage, LEAD_STAGE_LABELS
from app.services.common.industry_taxonomy import normalize_industry
from app.services.funnel_helpers import (
    STAGE_ORDER, ACTIVE_STAGES, STAGE_SCORES,
    STAGE_STRATEGIES, INDUSTRY_CONVERSION_BENCHMARKS,
    calc_all_factors, calc_weighted_probability, calc_confidence,
    detect_trend_direction, calc_daily_avg, calc_wow_change,
    group_leads_by_cohort, calc_cohort_stats, find_best_worst_cohorts,
    build_priority_actions, detect_risks, suggest_time_window,
    calc_industry_stats,
)
from app.utils import utcnow


BOTTLENECK_SUGGESTIONS = {
    "new": "优化线索获取渠道，提高线索质量；加强首次联系速度",
    "contacted": "改进沟通策略，提供更有针对性的解决方案；加强需求挖掘",
    "interested": "加快报价速度，提供差异化方案；增加决策者接触",
    "quoted": "优化报价策略，增加增值服务；缩短决策周期",
}


class FunnelAnalyticsService:
    """销售漏斗分析服务"""

    async def get_funnel_stats(self) -> dict:
        """获取漏斗统计

        Returns:
            dict: 各阶段的数量和占比
        """
        db = SessionLocal()
        try:
            leads = db.query(LeadStage).all()
            stage_counts = {s: 0 for s in STAGE_ORDER}
            for lead in leads:
                if lead.stage in stage_counts:
                    stage_counts[lead.stage] += 1

            total = sum(stage_counts[s] for s in ACTIVE_STAGES)
            stages = []
            for stage in STAGE_ORDER:
                count = stage_counts[stage]
                pct = round(count / total * 100, 1) if total > 0 else 0
                stages.append({
                    "stage": stage,
                    "label": LEAD_STAGE_LABELS.get(stage, stage),
                    "count": count,
                    "percentage": pct,
                })

            return {"success": True, "stages": stages, "total": total}
        except Exception as e:
            logger.error(f"获取漏斗统计失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def get_conversion_rates(self) -> dict:
        """获取漏斗转化率

        Returns:
            dict: 各阶段间转化率和总体转化率
        """
        db = SessionLocal()
        try:
            leads = db.query(LeadStage).all()
            stage_counts = {s: 0 for s in STAGE_ORDER}
            for lead in leads:
                if lead.stage in stage_counts:
                    stage_counts[lead.stage] += 1

            transitions = [
                ("new", "contacted", "新线索→已联系"),
                ("contacted", "interested", "已联系→有意向"),
                ("interested", "quoted", "有意向→已报价"),
                ("quoted", "won", "已报价→已成交"),
            ]

            cumulative = {}
            for i, stage in enumerate(ACTIVE_STAGES):
                cumulative[stage] = sum(
                    stage_counts[ACTIVE_STAGES[j]]
                    for j in range(i, len(ACTIVE_STAGES))
                )

            stage_conversions = []
            for from_s, to_s, label in transitions:
                from_count = cumulative.get(from_s, 0)
                to_count = cumulative.get(to_s, 0)
                rate = round(to_count / from_count * 100, 1) if from_count > 0 else 0
                stage_conversions.append({
                    "from": from_s, "to": to_s, "label": label,
                    "from_count": from_count, "to_count": to_count, "rate": rate,
                })

            new_count = cumulative.get("new", 0)
            won_count = stage_counts["won"]
            overall = round(won_count / new_count * 100, 1) if new_count > 0 else 0

            return {
                "success": True,
                "stage_conversions": stage_conversions,
                "overall_conversion": overall,
                "new_count": new_count,
                "won_count": won_count,
            }
        except Exception as e:
            logger.error(f"获取转化率失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def get_bottleneck_analysis(self) -> dict:
        """瓶颈分析

        Returns:
            dict: 瓶颈阶段和改进建议
        """
        db = SessionLocal()
        try:
            leads = db.query(LeadStage).all()
            stage_counts = {s: 0 for s in STAGE_ORDER}
            for lead in leads:
                if lead.stage in stage_counts:
                    stage_counts[lead.stage] += 1

            transitions = [
                ("new", "contacted"), ("contacted", "interested"),
                ("interested", "quoted"), ("quoted", "won"),
            ]

            worst_stage = None
            worst_rate = 100.0
            for from_s, to_s in transitions:
                from_c = stage_counts[from_s]
                to_c = stage_counts[to_s]
                rate = (to_c / from_c * 100) if from_c > 0 else 0
                if rate < worst_rate:
                    worst_rate = rate
                    worst_stage = from_s

            suggestion = BOTTLENECK_SUGGESTIONS.get(worst_stage, "持续优化各阶段转化率") if worst_stage else "暂无足够数据"

            return {
                "success": True,
                "bottleneck_stage": worst_stage,
                "bottleneck_label": LEAD_STAGE_LABELS.get(worst_stage, worst_stage) if worst_stage else None,
                "bottleneck_rate": round(worst_rate, 1),
                "stage_counts": stage_counts,
                "suggestions": suggestion,
            }
        except Exception as e:
            logger.error(f"瓶颈分析失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def predict_close_probability(self, company_id: int) -> dict:
        """预测成交概率

        基于多维度特征（阶段、联系人、资本、跟进、验证、时效）加权评分

        Args:
            company_id: 企业 ID

        Returns:
            dict: 包含 probability/factors/confidence
        """
        db = SessionLocal()
        try:
            company = db.query(Company).filter(Company.id == company_id).first()
            if not company:
                return {"success": False, "message": "企业不存在"}

            lead = db.query(LeadStage).filter(LeadStage.company_id == company_id).first()
            if not lead:
                return {
                    "success": True, "company_id": company_id,
                    "probability": 0, "factors": {}, "confidence": 0,
                }

            factors = calc_all_factors(db, company, lead)
            probability = calc_weighted_probability(factors)
            confidence = calc_confidence(factors)

            return {
                "success": True,
                "company_id": company_id,
                "company_name": company.name,
                "stage": lead.stage,
                "probability": probability,
                "factors": factors,
                "confidence": confidence,
            }
        except Exception as e:
            logger.error(f"预测成交概率失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def get_funnel_trend(self, days: int = 30) -> dict:
        """获取漏斗时序趋势

        按天统计各阶段数量变化，计算日均指标和趋势方向

        Args:
            days: 回溯天数，默认30天

        Returns:
            dict: 时序趋势数据
        """
        db = SessionLocal()
        try:
            since = utcnow() - timedelta(days=days)
            leads = db.query(LeadStage).filter(LeadStage.created_at >= since).all()

            daily = defaultdict(lambda: {s: 0 for s in STAGE_ORDER})
            for lead in leads:
                day_key = lead.created_at.strftime("%Y-%m-%d") if lead.created_at else "unknown"
                if lead.stage in daily[day_key]:
                    daily[day_key][lead.stage] += 1

            trend_data = []
            for day_key in sorted(daily.keys()):
                counts = daily[day_key]
                total_active = sum(counts[s] for s in ACTIVE_STAGES)
                trend_data.append({"date": day_key, "stages": counts, "total_active": total_active})

            return {
                "success": True,
                "period_days": days,
                "trend_data": trend_data,
                "trend_direction": detect_trend_direction(trend_data),
                "daily_avg_new": calc_daily_avg(trend_data, "new", days),
                "daily_avg_won": calc_daily_avg(trend_data, "won", days),
                "wow_change": calc_wow_change(trend_data),
            }
        except Exception as e:
            logger.error(f"获取漏斗趋势失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def get_cohort_analysis(self, cohort_period: str = "weekly") -> dict:
        """队列分析

        按创建时间将线索分组，比较不同队列的转化表现

        Args:
            cohort_period: 分组周期 weekly/monthly

        Returns:
            dict: 队列分析数据
        """
        db = SessionLocal()
        try:
            leads = db.query(LeadStage).all()
            if not leads:
                return {"success": True, "cohorts": [], "best_cohort": None, "worst_cohort": None}

            cohorts = group_leads_by_cohort(leads, cohort_period)
            cohort_stats = []
            for cohort_key in sorted(cohorts.keys()):
                cohort_stats.append(calc_cohort_stats(cohort_key, cohorts[cohort_key]))

            best, worst = find_best_worst_cohorts(cohort_stats)

            return {
                "success": True,
                "cohort_period": cohort_period,
                "cohorts": cohort_stats,
                "best_cohort": best,
                "worst_cohort": worst,
            }
        except Exception as e:
            logger.error(f"队列分析失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def get_action_recommendations(self, company_id: int) -> dict:
        """为指定企业生成可操作的行动建议

        基于当前阶段、历史跟进、预测概率生成优先行动和风险提示

        Args:
            company_id: 企业 ID

        Returns:
            dict: 行动建议
        """
        db = SessionLocal()
        try:
            company = db.query(Company).filter(Company.id == company_id).first()
            if not company:
                return {"success": False, "message": "企业不存在"}

            lead = db.query(LeadStage).filter(LeadStage.company_id == company_id).first()
            if not lead:
                return {"success": True, "company_id": company_id, "recommendations": []}

            return {
                "success": True,
                "company_id": company_id,
                "company_name": company.name,
                "current_stage": lead.stage,
                "priority_actions": build_priority_actions(db, company_id, lead),
                "stage_strategy": STAGE_STRATEGIES.get(lead.stage, "持续跟进"),
                "risk_warnings": detect_risks(db, company_id, lead),
                "time_window": suggest_time_window(lead),
            }
        except Exception as e:
            logger.error(f"生成行动建议失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    async def get_industry_benchmark(self, industry: str) -> dict:
        """获取行业转化率基准

        计算指定行业的实际转化率，与内置基准和全局对比

        Args:
            industry: 行业名称

        Returns:
            dict: 行业基准数据
        """
        db = SessionLocal()
        try:
            normalized = normalize_industry(industry)
            companies = db.query(Company).filter(Company.industry == industry).all()
            if not companies:
                companies = db.query(Company).filter(Company.industry == normalized).all()

            company_ids = [c.id for c in companies]
            leads = db.query(LeadStage).filter(LeadStage.company_id.in_(company_ids)).all() if company_ids else []

            industry_stats = calc_industry_stats(leads)
            benchmark = INDUSTRY_CONVERSION_BENCHMARKS.get(normalized, {"avg_conversion": 15.0, "avg_cycle_days": 50})

            all_leads = db.query(LeadStage).all()
            global_stats = calc_industry_stats(all_leads)

            deviation = round(industry_stats["conversion_rate"] - global_stats["conversion_rate"], 1) if global_stats["total"] > 0 else 0

            return {
                "success": True,
                "industry": industry,
                "normalized_industry": normalized,
                "industry_stats": industry_stats,
                "benchmark": benchmark,
                "global_stats": global_stats,
                "deviation_from_global": deviation,
            }
        except Exception as e:
            logger.error(f"获取行业基准失败: {e}")
            return {"success": False, "message": str(e)}
        finally:
            db.close()


funnel_analytics_service = FunnelAnalyticsService()
