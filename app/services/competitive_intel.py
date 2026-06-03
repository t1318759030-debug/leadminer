"""竞争情报服务：竞品分析、供应链发现、行业格局分析、竞争定位、SWOT分析"""

from loguru import logger
from app.database import SessionLocal
from app.models.company import Company
from app.models.competitive_report import CompetitorReport, SupplyChainRelation
from app.llm.providers import LLMMessage, router
from app.tools.tools.company_graph import CompanyGraphStore
from app.services.common.capital_parser import parse_capital
from app.services.common.scope_analyzer import extract_scope_keywords, scope_similarity_jaccard, extract_pain_points
from app.services.common.industry_taxonomy import normalize_industry, get_industry_group
from app.services.competitive_helpers import (
    validate_llm_json, classify_quadrant, confidence_level,
    calc_region_distribution, calc_market_concentration,
    build_competitor_analysis, flatten_supply_chain_data, infer_relation_semantic,
    fallback_swot, calc_positioning_dimensions,
)
from app.services.common.industry_taxonomy import INDUSTRY_GROUPS
from app.services.common.company_utils import company_to_dict

_UPSTREAM_KW = ["原材料", "零部件", "设备", "元器件", "硬件", "钢材", "芯片", "组件"]
_DOWNSTREAM_KW = ["销售", "代理", "经销", "服务", "应用", "零售", "分销"]
_PRODUCTION_KW = ["制造", "生产", "加工", "研发", "开发"]

class CompetitiveIntelService:
    """竞争情报服务"""

    async def analyze_competitors(self, company_id: int) -> dict:
        """分析目标企业的竞争对手

        Args:
            company_id: 目标企业ID

        Returns:
            包含竞品列表和AI分析的字典
        """
        db = SessionLocal()
        try:
            company = db.query(Company).filter(Company.id == company_id).first()
            if not company:
                return {"success": False, "message": f"企业ID {company_id} 不存在"}

            peers = self._find_peer_companies(db, company)
            if not peers:
                self._save_competitor_report(db, company_id, [], "未找到同行业企业")
                return {"success": True, "company_id": company_id, "competitors": [], "analysis": "未找到同行业企业"}

            competitors = await self._llm_analyze_competitors(company, peers)
            if competitors is None:
                competitors = self._find_similar_by_scope(
                    company.business_scope or "", [company_to_dict(p) for p in peers],
                )

            analysis = build_competitor_analysis(company.name, competitors)
            self._save_competitor_report(db, company_id, competitors, analysis)

            return {
                "success": True, "company": company.name,
                "competitors": competitors if isinstance(competitors, list) else [],
                "analysis": analysis,
            }
        except Exception as e:
            db.rollback()
            logger.error(f"竞品分析失败: {e}")
            return {"success": False, "message": f"竞品分析失败: {e}"}
        finally:
            db.close()

    async def find_supply_chain(self, company_id: int) -> dict:
        """发现供应链关系（语义增强版）

        Args:
            company_id: 目标企业ID

        Returns:
            包含上下游关系的字典，每条关系含置信度分级
        """
        db = SessionLocal()
        try:
            company = db.query(Company).filter(Company.id == company_id).first()
            if not company:
                return {"success": False, "message": f"企业ID {company_id} 不存在"}

            candidates = self._find_supply_candidates(db, company)
            graph_relations = self._safe_get_graph_relations(company.name)

            relations = await self._llm_analyze_supply_chain(company, candidates)
            if relations is None:
                relations = self._semantic_supply_chain(company, candidates)

            self._merge_graph_relations(relations, graph_relations)
            self._save_supply_chain_relations(db, company_id, relations)

            return {"success": True, "company": company.name, "relations": relations}
        except Exception as e:
            db.rollback()
            logger.error(f"供应链发现失败: {e}")
            return {"success": False, "message": f"供应链发现失败: {e}"}
        finally:
            db.close()

    async def get_industry_landscape(self, industry: str, location: str = None) -> dict:
        """获取行业竞争格局

        Args:
            industry: 行业名称
            location: 可选地区筛选

        Returns:
            包含行业统计和头部企业的字典
        """
        db = SessionLocal()
        try:
            query = self._build_industry_query(db, industry)
            if location:
                query = query.filter((Company.province == location) | (Company.city == location))

            total_count = query.count()
            all_companies = query.all()
            sorted_companies = sorted(
                all_companies, key=lambda c: parse_capital(c.registered_capital), reverse=True,
            )

            return {
                "success": True, "industry": industry, "location": location,
                "total_count": total_count,
                "top_companies": [company_to_dict(c) for c in sorted_companies[:10]],
                "region_distribution": calc_region_distribution(all_companies),
                "market_concentration": calc_market_concentration(all_companies, parse_capital),
            }
        except Exception as e:
            logger.error(f"行业格局分析失败: {e}")
            return {"success": False, "message": f"行业格局分析失败: {e}"}
        finally:
            db.close()

    async def competitive_positioning(self, company_id: int) -> dict:
        """竞争定位矩阵分析（资本实力、业务广度、地域覆盖、行业地位）

        Args:
            company_id: 目标企业ID

        Returns:
            定位矩阵 + 象限分类（领导者/挑战者/追随者/利基者）
        """
        db = SessionLocal()
        try:
            company = db.query(Company).filter(Company.id == company_id).first()
            if not company:
                return {"success": False, "message": f"企业ID {company_id} 不存在"}

            peers = self._find_peer_companies(db, company)
            dims = calc_positioning_dimensions(company, peers)
            market_power = (dims["capital_strength"]["value"] + dims["industry_position"]["value"]) / 2
            differentiation = (dims["business_breadth"]["value"] + dims["geographic_coverage"]["value"]) / 2
            quadrant = classify_quadrant(market_power, differentiation)

            return {
                "success": True, "company": company.name, "dimensions": dims,
                "market_power": round(market_power, 1),
                "differentiation": round(differentiation, 1),
                "quadrant": quadrant,
            }
        except Exception as e:
            logger.error(f"竞争定位分析失败: {e}")
            return {"success": False, "message": f"竞争定位分析失败: {e}"}
        finally:
            db.close()

    async def swot_analysis(self, company_id: int) -> dict:
        """SWOT 分析：基于企业信息和竞品对比生成优势、劣势、机会、威胁

        Args:
            company_id: 目标企业ID

        Returns:
            SWOT 四维度分析结果
        """
        db = SessionLocal()
        try:
            company = db.query(Company).filter(Company.id == company_id).first()
            if not company:
                return {"success": False, "message": f"企业ID {company_id} 不存在"}

            peers = self._find_peer_companies(db, company)
            peer_summary = "\n".join(
                f"- {p.name}: 资本={p.registered_capital or '未知'}, 经营范围={p.business_scope or '未知'}"
                for p in peers[:8]
            )
            pain_points = extract_pain_points(company.business_scope or "", company.industry or "")
            pain_text = "、".join(pain_points[:5]) if pain_points else "无明确痛点"

            result = await self._llm_swot(company, peer_summary, pain_text)
            if result is not None:
                return {"success": True, "company": company.name, "swot": result}

            return {
                "success": True, "company": company.name,
                "swot": fallback_swot(company, peers, pain_points),
            }
        except Exception as e:
            logger.error(f"SWOT分析失败: {e}")
            return {"success": False, "message": f"SWOT分析失败: {e}"}
        finally:
            db.close()

    def _find_peer_companies(self, db, company: Company) -> list:
        """查找同行业企业（全国范围，按注册资本排序取 Top 20）"""
        query = db.query(Company).filter(Company.id != company.id)
        exact = query.filter(Company.industry == company.industry).all()
        if len(exact) >= 20:
            return sorted(exact, key=lambda c: parse_capital(c.registered_capital), reverse=True)[:20]

        group = get_industry_group(company.industry or "")
        if group:
            group_industries = INDUSTRY_GROUPS.get(group, [])
            fuzzy = query.filter(Company.industry.in_(group_industries)).all()
            seen_ids = {c.id for c in exact}
            for c in fuzzy:
                if c.id not in seen_ids:
                    exact.append(c)
                    seen_ids.add(c.id)

        return sorted(exact, key=lambda c: parse_capital(c.registered_capital), reverse=True)[:20]

    def _build_industry_query(self, db, industry: str):
        """构建行业查询（精确匹配优先，模糊匹配兜底）"""
        norm = normalize_industry(industry)
        query = db.query(Company).filter(Company.industry == norm)
        if query.first():
            return query
        group = get_industry_group(industry)
        if group:
            group_industries = INDUSTRY_GROUPS.get(group, [])
            if group_industries:
                return db.query(Company).filter(Company.industry.in_(group_industries))
        return query

    def _find_similar_by_scope(self, target_scope: str, companies: list, top_k: int = 5) -> list:
        """基于经营范围关键词匹配相似企业"""
        if not target_scope or not companies:
            return []
        scored = []
        for comp in companies:
            scope = comp.get("business_scope") or ""
            if not scope:
                continue
            score = scope_similarity_jaccard(target_scope, scope)
            if score > 0:
                scored.append({**comp, "similarity_score": round(score, 2)})
        scored.sort(key=lambda x: x["similarity_score"], reverse=True)
        return scored[:top_k]

    async def _llm_analyze_competitors(self, company: Company, peers: list) -> list | None:
        """使用 LLM 分析竞争对手"""
        try:
            peer_info = "\n".join(
                f"- {p.name}: 经营范围={p.business_scope or '未知'}, 注册资本={p.registered_capital or '未知'}"
                for p in peers[:10]
            )
            messages = [
                LLMMessage(role="system", content="你是一个企业竞争分析专家，请用中文回答。只返回JSON，不要其他文字。"),
                LLMMessage(role="user", content=(
                    f"目标企业: {company.name}\n经营范围: {company.business_scope or '未知'}\n"
                    f"注册资本: {company.registered_capital or '未知'}\n\n同行业企业:\n{peer_info}\n\n"
                    f"返回JSON: {{\"competitors\": [{{\"name\": \"企业名\", \"similarity\": 0.0-1.0, \"reason\": \"原因\"}}]}}"
                )),
            ]
            resp = await router.chat(messages, temperature=0.3, max_tokens=2048)
            if not resp.success:
                logger.warning(f"LLM 竞品分析失败: {resp.error}")
                return None
            data = validate_llm_json(resp.content, ["competitors"])
            return data.get("competitors", []) if data else None
        except Exception as e:
            logger.warning(f"LLM 竞品分析解析失败: {e}")
            return None

    async def _llm_analyze_supply_chain(self, company: Company, candidates: list) -> list | None:
        """使用 LLM 分析供应链关系"""
        try:
            cand_info = "\n".join(f"- {c['name']}: 经营范围={c.get('business_scope', '未知')}" for c in candidates[:10])
            messages = [
                LLMMessage(role="system", content="你是一个供应链分析专家，请用中文回答。只返回JSON，不要其他文字。"),
                LLMMessage(role="user", content=(
                    f"目标企业: {company.name}\n经营范围: {company.business_scope or '未知'}\n\n"
                    f"候选关联企业:\n{cand_info}\n\n"
                    f"返回JSON: {{\"upstream\": [{{\"name\": \"企业名\", \"confidence\": 0.0-1.0, \"reason\": \"原因\"}}], "
                    f"\"downstream\": [{{\"name\": \"企业名\", \"confidence\": 0.0-1.0, \"reason\": \"原因\"}}], "
                    f"\"partners\": [{{\"name\": \"企业名\", \"confidence\": 0.0-1.0, \"reason\": \"原因\"}}]}}"
                )),
            ]
            resp = await router.chat(messages, temperature=0.3, max_tokens=2048)
            if not resp.success:
                return None
            data = validate_llm_json(resp.content, ["upstream", "downstream", "partners"])
            if data is None:
                return None
            return flatten_supply_chain_data(data)
        except Exception as e:
            logger.warning(f"LLM 供应链分析解析失败: {e}")
            return None

    def _semantic_supply_chain(self, company: Company, candidates: list) -> list:
        """语义增强的供应链推断（LLM 降级方案）"""
        scope = company.business_scope or ""
        relations = []
        for c in candidates:
            c_scope = c.get("business_scope", "")
            rel_type, conf = infer_relation_semantic(scope, c_scope, _UPSTREAM_KW, _DOWNSTREAM_KW, _PRODUCTION_KW)
            if rel_type:
                relations.append({
                    "name": c["name"], "relation_type": rel_type,
                    "confidence": conf, "confidence_level": confidence_level(conf),
                    "reason": "基于经营范围语义推断",
                })
        return relations

    def _find_supply_candidates(self, db, company: Company) -> list:
        """推断可能的供应链候选企业"""
        keywords = extract_scope_keywords(company.business_scope)
        candidates = []
        for kw in keywords[:3]:
            for r in db.query(Company).filter(Company.business_scope.contains(kw), Company.id != company.id).limit(10).all():
                if not any(c["id"] == r.id for c in candidates):
                    candidates.append(company_to_dict(r))
        return candidates[:20]

    def _save_supply_chain_relations(self, db, company_id: int, relations: list):
        """保存供应链关系到数据库"""
        for rel in relations:
            target = db.query(Company).filter(Company.name == rel["name"]).first()
            if not target:
                continue
            exists = db.query(SupplyChainRelation).filter(
                SupplyChainRelation.source_company_id == company_id,
                SupplyChainRelation.target_company_id == target.id,
                SupplyChainRelation.relation_type == rel.get("relation_type", "competitor"),
            ).first()
            if exists:
                continue
            db.add(SupplyChainRelation(
                source_company_id=company_id, target_company_id=target.id,
                relation_type=rel.get("relation_type", "competitor"),
                confidence=rel.get("confidence", 0.5), evidence=rel.get("reason", ""),
            ))
        db.commit()

    async def _llm_swot(self, company: Company, peer_summary: str, pain_text: str) -> dict | None:
        """使用 LLM 生成 SWOT 分析"""
        try:
            messages = [
                LLMMessage(role="system", content="你是一个企业战略分析专家，请用中文回答。只返回JSON，不要其他文字。"),
                LLMMessage(role="user", content=(
                    f"目标企业: {company.name}\n行业: {company.industry or '未知'}\n"
                    f"注册资本: {company.registered_capital or '未知'}\n"
                    f"经营范围: {company.business_scope or '未知'}\n"
                    f"省份: {company.province or '未知'}\n"
                    f"行业痛点: {pain_text}\n\n主要竞品:\n{peer_summary}\n\n"
                    f"返回JSON: {{\"strengths\": [\"优势1\"], \"weaknesses\": [\"劣势1\"], "
                    f"\"opportunities\": [\"机会1\"], \"threats\": [\"威胁1\"]}}"
                )),
            ]
            resp = await router.chat(messages, temperature=0.3, max_tokens=2048)
            if not resp.success:
                return None
            return validate_llm_json(resp.content, ["strengths", "weaknesses", "opportunities", "threats"])
        except Exception as e:
            logger.warning(f"LLM SWOT分析失败: {e}")
            return None

    def _save_competitor_report(self, db, company_id: int, competitors: list, analysis: str):
        """保存竞品分析报告"""
        db.add(CompetitorReport(
            company_id=company_id,
            competitors=competitors if isinstance(competitors, list) else [],
            analysis=analysis,
        ))
        db.commit()

    def _safe_get_graph_relations(self, company_name: str) -> list:
        """安全获取图谱关系"""
        try:
            return CompanyGraphStore().get_relations(company_name)
        except Exception as e:
            logger.debug(f"获取图谱关系失败: {e}")
            return []

    def _merge_graph_relations(self, relations: list, graph_relations: list):
        """将图谱关系合并到关系列表（去重）"""
        existing_names = {r.get("name") for r in relations}
        for gr in graph_relations:
            if gr["target"] not in existing_names:
                relations.append({
                    "name": gr["target"], "relation_type": gr["relation"],
                    "confidence": gr.get("confidence", 0.5),
                    "confidence_level": confidence_level(gr.get("confidence", 0.5)),
                    "reason": "来自公司关系图谱",
                })
                existing_names.add(gr["target"])

competitive_intel_service = CompetitiveIntelService()
