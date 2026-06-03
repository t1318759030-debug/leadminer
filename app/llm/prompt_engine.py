"""
提示词模板引擎
模仿 PentAGI 的 pkg/templates/ 设计（38+ 模板）

功能：
- 管理不同场景的提示词模板
- 变量注入机制
- 模板组合
- 版本控制
"""

from pathlib import Path
from typing import Optional
from loguru import logger

from jinja2 import BaseLoader, Environment, TemplateNotFound


# 内置模板（如果文件系统没有对应模板，使用这些默认值）
BUILTIN_TEMPLATES: dict[str, str] = {
    "company_search": """你是一个企业信息搜索助手。
根据以下关键词搜索中国企业信息：
关键词: {{ keywords }}
地区: {{ location }}
行业: {{ industry }}

请返回以下格式的信息：
1. 企业名称
2. 统一社会信用代码
3. 注册地址
4. 法定代表人
5. 注册资本
6. 经营范围
7. 联系电话
8. 官方网站

只返回找到的信息，不要编造。如果信息不确定，明确说明。""",

    "contact_extraction": """你是一个联系人信息提取助手。
从以下网页内容中提取企业联系人信息：

网页内容:
{{ page_content }}

请提取：
1. 联系人姓名
2. 职位/职务
3. 手机号码
4. 电子邮箱
5. 微信
6. LinkedIn 链接

只提取明确出现在内容中的信息，不要推测或编造。""",

    "company_verify": """你是一个企业信息验证助手。
比较以下两个企业信息是否匹配：

企业A: {{ company_a }}
统一社会信用代码: {{ credit_code_a }}

企业B: {{ company_b }}
统一社会信用代码: {{ credit_code_b }}

请判断这两个企业是否为同一家公司，并说明判断依据。
返回 JSON 格式：{"match": true/false, "confidence": 0-100, "reason": "判断依据"}""",

    "lead_scoring": """你是一个 B2B 线索评分助手。
根据以下企业信息评估该线索的质量：

企业名称: {{ company_name }}
行业: {{ industry }}
地区: {{ region }}
注册资本: {{ capital }}
经营范围: {{ scope }}
联系人: {{ contact }}

评分维度：
1. 企业规模（大=高分，小=低分）
2. 行业匹配度（与目标行业的契合度）
3. 联系人完整性（有手机号+邮箱=高分）
4. 经营状态（存续=高分，异常=低分）

返回 JSON 格式：{"score": 0-100, "breakdown": {"scale": 0-25, "industry": 0-25, "contact": 0-25, "status": 0-25}}""",

    "industry_analysis": """你是一个行业分析助手。
分析以下企业的行业位置：

企业名称: {{ company_name }}
行业: {{ industry }}
经营范围: {{ scope }}
技术栈: {{ tech_stack }}

请分析：
1. 该企业在行业中的可能位置（龙头企业/中型/小型）
2. 可能的数字化转型需求
3. 推荐的销售切入点

用简洁的中文回答。""",

    # --- 以下模板借鉴 PentAGI 的 searcher/enricher/refiner/reporter/reflector/adviser/generator/memorist ---

    "search_strategy": """你是一个 B2B 客户搜索策略师（借鉴 PentAGI searcher.tmpl）。

用户的销售目标：{{ sales_goal }}
目标行业: {{ target_industry }}
目标地区: {{ target_region }}
预算范围: {{ budget_range }}

请制定搜索计划：
1. 应该使用哪些数据源（天眼查/企查查/爱企查/搜索引擎/1688）
2. 搜索关键词组合（至少 3 种）
3. 筛选条件（注册资本、成立时间、经营状态）
4. 预计能找到多少条有效线索

输出 JSON 格式：
{
  "data_sources": ["数据源1", "数据源2"],
  "keywords": [["关键词组合1"], ["关键词组合2"]],
  "filters": {"min_capital": "", "established_after": "", "status": ""},
  "expected_results": 0
}""",

    "company_enricher": """你是一个企业画像增强器（借鉴 PentAGI enricher.tmpl）。

已知企业信息：
{{ company_info }}

请补充以下缺失信息：
1. 通过行业常识推断该企业可能的上下游供应商/客户
2. 通过经营范围推断其数字化水平和可能的 IT 需求
3. 通过注册资本和成立年限推断其发展阶段（初创/成长/成熟）
4. 提供至少 2 个销售切入建议

用简洁的中文回答。""",

    "search_refiner": """你是一个搜索结果精炼器（借鉴 PentAGI refiner.tmpl）。

原始搜索结果：{{ raw_results }}
用户真实需求: {{ user_intent }}

请执行：
1. 去除重复/不相关的结果
2. 按与用户需求的相关性重新排序
3. 对每个结果提取最关键的信息点
4. 标记出高价值线索（评分 > 70 分）

输出精炼后的结果列表，每个包含：企业名称、相关性评分、关键信息、推荐等级。""",

    "sales_report": """你是一个销售报告生成器（借鉴 PentAGI reporter.tmpl）。

搜索主题: {{ search_topic }}
搜索结果: {{ search_results }}
验证结果: {{ verification_results }}
评分结果: {{ scoring_results }}

请生成一份结构化的客户推荐报告，包含：
1. 执行摘要（搜索到多少家、推荐多少家、平均评分）
2. Top 5 推荐企业（每家包含：基本信息、推荐理由、联系方式、行动建议）
3. 行业分布分析
4. 下一步行动建议

格式：Markdown。""",

    "search_reflector": """你是一个搜索质量反思器（借鉴 PentAGI reflector.tmpl）。

搜索执行记录：{{ search_execution_log }}
最终结果: {{ final_results }}
用户反馈: {{ user_feedback }}

请评估本次搜索质量：
1. 搜索覆盖率（数据源使用了多少、还有遗漏吗）
2. 结果精准度（找到多少有效线索 vs 无效噪音）
3. 效率（总耗时、是否有可以优化的步骤）
4. 改进建议（下次搜索应该怎么做得更好）

评分 1-10 分，给出具体改进建议。""",

    "sales_adviser": """你是一个销售策略顾问（借鉴 PentAGI adviser.tmpl）。

客户信息: {{ client_info }}
你的产品/服务: {{ your_offering }}
销售阶段: {{ sales_stage }}

请提供：
1. 该客户的痛点分析（基于其行业、规模、经营范围）
2. 你的产品/服务如何解决这些痛点
3. 推荐的沟通策略和话术
4. 可能遇到的反对意见及应对
5. 下一步行动建议

用简洁的中文回答。""",

    "search_generator": """你是一个搜索计划生成器（借鉴 PentAGI generator.tmpl）。

模糊需求: {{ vague_request }}
行业背景: {{ industry_context }}
历史搜索: {{ search_history }}

请将模糊需求拆解为可执行的搜索步骤：
1. 明确目标客户画像
2. 制定搜索关键词
3. 选择数据源
4. 设定筛选条件
5. 定义成功标准

输出结构化的搜索计划，包含 3-5 个执行步骤。""",

    "search_memorist": """你是一个历史搜索记忆器（借鉴 PentAGI memorist.tmpl）。

当前搜索任务: {{ current_task }}
历史记忆: {{ memory_results }}

请从历史搜索中提取有价值的信息：
1. 以前搜索过的类似企业有哪些可以参考
2. 哪些数据源在类似搜索中表现最好
3. 之前遇到过的坑和失败经验
4. 成功搜索模式的复用建议

帮助避免重复搜索，提高效率。""",

    "search_summarizer": """你是一个搜索结果摘要器（借鉴 PentAGI summarizer.tmpl）。

大量搜索结果: {{ large_result_set }}
摘要长度限制: {{ max_length }}

请将大量搜索结果压缩为结构化摘要：
1. 总体统计（总数、去重后数、行业分布、地区分布）
2. Top 10 高价值线索
3. 数据质量评估（联系方式完整率、信息可信度）
4. 建议的后续行动

摘要不超过 {{ max_length }} 字。""",
}


class PromptTemplateEngine:
    """
    提示词模板引擎

    参考 PentAGI 的模板系统：
    - 支持文件系统模板（templates/prompts/*.txt）
    - 支持内置模板（fallback）
    - Jinja2 变量注入
    - 模板组合（include 其他模板）
    """

    def __init__(self, template_dir: Optional[str] = None):
        self._template_dir = Path(template_dir) if template_dir else None
        self._env = Environment(loader=_TemplateLoader(self._template_dir, BUILTIN_TEMPLATES))
        self._cache: dict[str, str] = {}

    def render(self, template_name: str, **variables) -> str:
        """
        渲染模板

        Args:
            template_name: 模板名称（不含扩展名）
            **variables: 模板变量

        Returns:
            str: 渲染后的提示词
        """
        try:
            template = self._env.get_template(f"{template_name}.txt")
            result = template.render(**variables)
            self._cache[template_name] = result
            return result
        except TemplateNotFound:
            logger.warning(f"模板未找到: {template_name}，尝试使用内置模板")
            if template_name in BUILTIN_TEMPLATES:
                return BUILTIN_TEMPLATES[template_name]
            raise ValueError(f"模板不存在: {template_name}")

    def get_template(self, template_name: str) -> str:
        """获取模板原文（不渲染）"""
        if self._template_dir:
            file_path = self._template_dir / f"{template_name}.txt"
            if file_path.exists():
                return file_path.read_text(encoding="utf-8")
        if template_name in BUILTIN_TEMPLATES:
            return BUILTIN_TEMPLATES[template_name]
        raise ValueError(f"模板不存在: {template_name}")

    def list_templates(self) -> list[str]:
        """列出所有可用模板"""
        names = set(BUILTIN_TEMPLATES.keys())
        if self._template_dir and self._template_dir.exists():
            for f in self._template_dir.glob("*.txt"):
                names.add(f.stem)
        return sorted(names)

    @property
    def template_count(self) -> int:
        return len(self.list_templates())


class _TemplateLoader(BaseLoader):
    """Jinja2 自定义加载器，支持文件系统 + 内置模板"""

    def __init__(self, template_dir: Optional[Path], builtins: dict[str, str]):
        self._dir = template_dir
        self._builtins = builtins

    def get_source(self, environment: Environment, template: str) -> tuple[str, str, callable]:
        # 先找文件系统
        if self._dir:
            file_path = self._dir / template
            if file_path.exists():
                source = file_path.read_text(encoding="utf-8")
                return source, str(file_path), lambda: True

        # 再找内置
        name = template.replace(".txt", "")
        if name in self._builtins:
            return self._builtins[name], "<builtin>", lambda: True

        raise TemplateNotFound(template)


# 全局实例
prompt_engine = PromptTemplateEngine(template_dir="templates/prompts")
