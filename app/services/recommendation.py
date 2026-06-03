"""AI 推荐引擎 — 基于企业画像和线索特征推荐相似/潜在客户

增强：模糊行业匹配 | 反馈闭环 | 多样性惩罚 | 冷启动处理 | 候选池优化 | 公共工具复用
"""

import json
from collections import Counter
from typing import Optional

from loguru import logger
from sqlalchemy import or_, func

from app.database import SessionLocal
from app.models.company import Company
from app.models.lead_stage import LeadStage
from app.models.recommendation import RecommendationFeedback
from app.llm.providers import LLMMessage, router
from app.services.common.industry_taxonomy import industry_similarity, normalize_industry, get_industry_group, INDUSTRY_GROUPS
from app.services.common.capital_parser import parse_capital
from app.services.common.scope_analyzer import extract_scope_keywords, scope_similarity_jaccard
from app.services.common.scoring import diversity_penalty
from app.services.common.company_utils import company_to_profile_dict

WEIGHTS = {"industry": 0.30, "location": 0.20, "capital": 0.20, "scope": 0.30}
CANDIDATE_LIMIT = 500
LLM_TOP_N = 30
EMPTY_PROFILE = {"industry_distribution": {}, "location_distribution": {}, "capital_range": {"min": None, "max": None}, "common_keywords": []}
FEEDBACK_WEIGHTS = {"accepted": 0.15, "rejected": -0.20, "ignored": -0.05}


class RecommendationService:
    """AI 推荐引擎 — 行业(30%) + 地区(20%) + 资本(20%) + 经营范围(30%) | 增强：模糊行业+反馈闭环+多样性+冷启动"""

    async def recommend_similar(self, company_id: int, limit: int = 10) -> list[dict]:
        """基于指定企业推荐相似企业"""
        db = SessionLocal()
        try:
            target = db.query(Company).filter(Company.id == company_id).first()
            if not target:
                logger.warning(f"推荐引擎: 企业 {company_id} 不存在")
                return []

            target_profile = company_to_profile_dict(target)
            candidates = self._find_candidates(db, target)
            lead_ids = self._get_lead_company_ids(db)
            feedback_map = self._load_feedback_map(db, company_id)

            results = []
            for c in candidates:
                if c.id == company_id or c.id in lead_ids:
                    continue
                sub = self._calc_subscores(target_profile, company_to_profile_dict(c))
                score = self._combine_subscores(sub)
                final = max(0.0, min(1.0, score + feedback_map.get(c.id, 0.0)))
                results.append(self._to_result(c, final, sub))

            results.sort(key=lambda x: x["similarity"], reverse=True)
            results = await self._refine_top_n_with_llm(results, target.business_scope)
            results = self._apply_diversity(results)
            return results[:limit]
        except Exception as e:
            logger.error(f"推荐相似企业失败: {e}")
            return []
        finally:
            db.close()

    async def recommend_by_profile(
        self, industry: str, location: Optional[str] = None,
        capital_range: Optional[tuple] = None, limit: int = 10,
    ) -> list[dict]:
        """基于画像特征推荐企业（从已成交线索中提取共性特征）"""
        db = SessionLocal()
        try:
            won_profiles = self._get_won_profiles(db)
            target = self._build_target_profile(industry, location, capital_range, won_profiles)
            candidates = self._search_by_profile(db, target)
            lead_ids = self._get_lead_company_ids(db)

            results = []
            for c in candidates:
                if c.id in lead_ids:
                    continue
                sub = self._calc_subscores(target, company_to_profile_dict(c))
                score = self._combine_subscores(sub)
                results.append(self._to_result(c, score, sub))

            results.sort(key=lambda x: x["similarity"], reverse=True)
            results = self._apply_diversity(results)
            return results[:limit]
        except Exception as e:
            logger.error(f"画像推荐失败: {e}")
            return []
        finally:
            db.close()

    async def get_lead_profile(self) -> dict:
        """分析已有线索的共性特征（行业分布、地区分布、资本范围、关键词）"""
        db = SessionLocal()
        try:
            leads = db.query(LeadStage).filter(
                LeadStage.stage.in_(["won", "interested"])
            ).all()
            if not leads:
                return EMPTY_PROFILE.copy()

            industries, locations, capitals, all_kw = [], [], [], []
            for lead in leads:
                co = lead.company
                if not co:
                    continue
                if co.industry:
                    industries.append(co.industry)
                loc = f"{co.province or ''}{co.city or ''}".strip()
                if loc:
                    locations.append(loc)
                cap = parse_capital(co.registered_capital)
                if cap > 0:
                    capitals.append(cap)
                all_kw.extend(extract_scope_keywords(co.business_scope))

            return {
                "industry_distribution": dict(Counter(industries)),
                "location_distribution": dict(Counter(locations)),
                "capital_range": {"min": min(capitals) if capitals else None, "max": max(capitals) if capitals else None},
                "common_keywords": [kw for kw, _ in Counter(all_kw).most_common(20)],
            }
        except Exception as e:
            logger.error(f"线索画像分析失败: {e}")
            return EMPTY_PROFILE.copy()
        finally:
            db.close()

    def record_feedback(self, source_company_id: int, recommended_company_id: int, action: str) -> bool:
        """记录推荐反馈（accepted/rejected/ignored）"""
        if action not in FEEDBACK_WEIGHTS:
            logger.warning(f"无效的反馈行为: {action}")
            return False
        db = SessionLocal()
        try:
            db.add(RecommendationFeedback(
                source_company_id=source_company_id,
                recommended_company_id=recommended_company_id, action=action,
            ))
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"记录推荐反馈失败: {e}")
            return False
        finally:
            db.close()

    def _calc_subscores(self, a: dict, b: dict) -> dict[str, float]:
        """计算各维度子分数"""
        return {
            "industry": self._industry_score(a, b),
            "location": self._location_score(a, b),
            "capital": self._capital_score(a, b),
            "scope": self._scope_score(a, b),
        }

    def _combine_subscores(self, sub: dict[str, float]) -> float:
        """将子分数按权重组合为总分"""
        return sum(WEIGHTS[k] * sub[k] for k in WEIGHTS)

    def _industry_score(self, a: dict, b: dict) -> float:
        """行业匹配：使用行业分类体系计算模糊相似度"""
        ia, ib = (a.get("industry") or "").strip(), (b.get("industry") or "").strip()
        return industry_similarity(ia, ib) if ia and ib else 0.0

    def _location_score(self, a: dict, b: dict) -> float:
        """地区匹配：同城市 1.0，同省 0.5，否则 0"""
        ca, cb = (a.get("city") or "").strip(), (b.get("city") or "").strip()
        pa, pb = (a.get("province") or "").strip(), (b.get("province") or "").strip()
        if ca and cb and ca == cb:
            return 1.0
        return 0.5 if pa and pb and pa == pb else 0.0

    def _capital_score(self, a: dict, b: dict) -> float:
        """注册资本相近：比值越接近 1 得分越高"""
        ca, cb = parse_capital(a.get("registered_capital")), parse_capital(b.get("registered_capital"))
        return min(ca, cb) / max(ca, cb) if ca > 0 and cb > 0 else 0.0

    def _scope_score(self, a: dict, b: dict) -> float:
        """经营范围相似度（使用公共 scope_analyzer）"""
        return scope_similarity_jaccard(a.get("business_scope"), b.get("business_scope"))

    def _calculate_similarity(self, a: dict, b: dict) -> float:
        """计算两个企业画像的综合相似度（兼容旧接口）"""
        if not a and not b:
            return 0.0
        sub = self._calc_subscores(a, b)
        return self._combine_subscores(sub)

    def _parse_capital(self, capital_str: str | None) -> float | None:
        """解析注册资本（兼容旧接口，返回 None 而非 0.0 表示无法解析）"""
        if not capital_str or not str(capital_str).strip():
            return None
        result = parse_capital(capital_str)
        return result if result > 0 else None

    def _extract_scope_keywords(self, scope: str | None) -> list[str]:
        """从经营范围提取关键词（兼容旧接口）"""
        return extract_scope_keywords(scope)

    def _to_result(self, c, score: float, sub: dict[str, float]) -> dict:
        """将候选企业转为推荐结果字典"""
        return {
            "company_id": c.id, "company_name": c.name, "industry": c.industry,
            "location": f"{c.province or ''}{c.city or ''}",
            "registered_capital": c.registered_capital,
            "business_scope": c.business_scope,
            "similarity": round(score, 4), "lead_score": c.lead_score or 0,
            "_subscores": sub,
        }

    def _build_industry_filter(self, industry: Optional[str]) -> list:
        """构建行业过滤条件（同组内行业均可匹配），返回 SQLAlchemy 过滤列表"""
        if not industry:
            return []
        norm = normalize_industry(industry)
        group = get_industry_group(norm)
        if group:
            group_industries = INDUSTRY_GROUPS.get(group, [])
            if group_industries:
                return [Company.industry.in_(group_industries)]
        return [Company.industry == industry]

    def _find_candidates(self, db, target: Company) -> list:
        """在数据库中查找候选企业（同行业组 OR 同省份 OR 同城市）"""
        filters = self._build_industry_filter(target.industry)
        if target.province:
            filters.append(Company.province == target.province)
        if target.city:
            filters.append(Company.city == target.city)
        query = db.query(Company).filter(Company.id != target.id)
        if filters:
            query = query.filter(or_(*filters))
        return query.limit(CANDIDATE_LIMIT).all()

    def _get_lead_company_ids(self, db) -> set[int]:
        """获取已在线索管理中的企业 ID 集合"""
        rows = db.query(LeadStage.company_id).all()
        return {r[0] for r in rows if r[0] is not None}

    def _get_won_profiles(self, db) -> list[dict]:
        """获取已成交/有意向线索的企业画像"""
        return [
            company_to_profile_dict(ls.company)
            for ls in db.query(LeadStage).filter(LeadStage.stage.in_(["won", "interested"])).all()
            if ls.company
        ]

    def _build_target_profile(
        self, industry: str, location: Optional[str],
        capital_range: Optional[tuple], won_profiles: list[dict],
    ) -> dict:
        """构建目标画像（结合用户输入和成交线索共性）"""
        profile = {"industry": industry}
        if location:
            profile["province"] = location
            if "省" not in location:
                profile["city"] = location
        if capital_range:
            profile["registered_capital"] = f"{(capital_range[0] + capital_range[1]) // 2}万人民币"
        elif won_profiles:
            caps = [c for c in (parse_capital(p.get("registered_capital")) for p in won_profiles) if c > 0]
            if caps:
                profile["registered_capital"] = f"{int(sum(caps) / len(caps))}万人民币"
        if won_profiles:
            kw = [k for p in won_profiles for k in extract_scope_keywords(p.get("business_scope"))]
            if kw:
                profile["business_scope"] = "；".join(k for k, _ in Counter(kw).most_common(5))
        return profile

    def _search_by_profile(self, db, profile: dict) -> list:
        """根据画像在数据库中搜索匹配企业（支持模糊行业匹配和冷启动）"""
        filters = self._build_industry_filter(profile.get("industry"))
        if profile.get("city"):
            filters.append(Company.city == profile["city"])
        elif profile.get("province"):
            filters.append(Company.province == profile["province"])
        query = db.query(Company)
        if filters:
            query = query.filter(or_(*filters))
        return query.limit(CANDIDATE_LIMIT).all()

    def _load_feedback_map(self, db, source_company_id: int) -> dict[int, float]:
        """加载历史反馈，返回 recommended_company_id → 累计调整值"""
        rows = db.query(
            RecommendationFeedback.recommended_company_id,
            RecommendationFeedback.action,
            func.count().label("cnt"),
        ).filter(
            RecommendationFeedback.source_company_id == source_company_id
        ).group_by(
            RecommendationFeedback.recommended_company_id,
            RecommendationFeedback.action,
        ).all()
        feedback_map: dict[int, float] = {}
        for row in rows:
            adj = feedback_map.get(row.recommended_company_id, 0.0)
            feedback_map[row.recommended_company_id] = adj + FEEDBACK_WEIGHTS.get(row.action, 0.0) * row.cnt
        return feedback_map

    def _apply_diversity(self, results: list[dict]) -> list[dict]:
        """多样性惩罚 + 清理内部字段"""
        if len(results) <= 3:
            for item in results:
                item.pop("_subscores", None)
            return results
        ind_p = diversity_penalty(results, "industry", threshold=0.85)
        loc_p = diversity_penalty(results, "location", threshold=0.85)
        for i, item in enumerate(results):
            item["similarity"] = round(item["similarity"] * ind_p[i] * loc_p[i], 4)
            item.pop("_subscores", None)
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results

    async def _refine_top_n_with_llm(self, results: list[dict], target_scope: Optional[str]) -> list[dict]:
        """对 top-N 候选使用 LLM 精炼经营范围相似度"""
        if not target_scope or not results:
            return results
        top_n = results[:LLM_TOP_N]
        for item in top_n:
            llm_score = await self._llm_scope_similarity(target_scope, item.get("business_scope"))
            if llm_score is not None:
                sub = item.get("_subscores", {})
                sub["scope"] = llm_score
                item["similarity"] = round(self._combine_subscores(sub), 4)
        top_n.sort(key=lambda x: x["similarity"], reverse=True)
        results[:LLM_TOP_N] = top_n
        return results

    async def _llm_scope_similarity(self, scope_a: Optional[str], scope_b: Optional[str]) -> Optional[float]:
        """使用 LLM 分析经营范围语义相似度，失败返回 None"""
        if not scope_a or not scope_b:
            return None
        try:
            messages = [
                LLMMessage(role="system", content="你是经营范围相似度分析助手。只返回 JSON。"),
                LLMMessage(role="user", content=(
                    f"分析经营范围语义相似度(0-1)。\nA: {scope_a}\nB: {scope_b}\n"
                    f'返回: {{"similarity": 0.85}}'
                )),
            ]
            resp = await router.chat(messages, temperature=0.1, max_tokens=100)
            if not resp.success:
                return None
            score = json.loads(resp.content).get("similarity")
            return float(score) if isinstance(score, (int, float)) and 0 <= score <= 1 else None
        except (json.JSONDecodeError, KeyError, TypeError):
            return None
        except Exception as e:
            logger.warning(f"LLM 经营范围分析失败: {e}")
            return None


recommendation_service = RecommendationService()
