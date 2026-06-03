"""跨模块公共基础设施：注册资本解析、行业分类、经营范围分析、通用评分、变更分析"""

from app.services.common.capital_parser import parse_capital, format_capital, calc_capital_score
from app.services.common.industry_taxonomy import normalize_industry, industry_similarity, get_industry_group
from app.services.common.scope_analyzer import extract_scope_keywords, scope_similarity_jaccard, extract_pain_points
from app.services.common.scoring import normalize_score, weighted_score, diversity_penalty
from app.services.common.change_analysis import calc_change_significance, semantic_diff
