"""
行业专用提示词模板
按行业提供专用提示词，提高提取准确率
"""

from typing import Optional


INDUSTRY_PROMPTS: dict[str, dict] = {
    "tech": {
        "company_search": """你是科技企业信息搜索助手。
搜索关键词: {{ keywords }}
地区: {{ location }}

关注以下信息：
1. 企业技术方向（AI/大数据/云计算/区块链等）
2. 技术专利和软著
3. 融资轮次和投资机构
4. 核心团队成员
5. 技术栈和开发工具

返回 JSON 格式。不要编造信息，只返回可验证的数据。""",
        "temperature": 0.2,
    },
    "finance": {
        "company_search": """你是金融企业信息搜索助手。
搜索关键词: {{ keywords }}
地区: {{ location }}

关注以下信息：
1. 金融牌照和监管备案
2. 管理资产规模
3. 核心业务线（银行/证券/保险/基金）
4. 监管处罚记录

返回 JSON 格式。不要编造信息，只返回可验证的数据。""",
        "temperature": 0.1,
    },
    "medical": {
        "company_search": """你是医疗/生物科技企业信息搜索助手。
搜索关键词: {{ keywords }}
地区: {{ location }}

关注以下信息：
1. 医疗器械注册证号
2. GMP/ISO 认证
3. 临床试验批件
4. 药品批准文号

返回 JSON 格式。不要编造信息，只返回可验证的数据。""",
        "temperature": 0.1,
    },
    "manufacturing": {
        "company_search": """你是制造业企业信息搜索助手。
搜索关键词: {{ keywords }}
地区: {{ location }}

关注以下信息：
1. 生产许可证
2. ISO 质量管理体系认证
3. 环保达标情况
4. 产能和产线规模

返回 JSON 格式。不要编造信息，只返回可验证的数据。""",
        "temperature": 0.2,
    },
    "education": {
        "company_search": """你是教育培训企业信息搜索助手。
搜索关键词: {{ keywords }}
地区: {{ location }}

关注以下信息：
1. 办学许可证
2. 师资规模和资质
3. 课程体系和认证
4. 学员规模和就业率

返回 JSON 格式。不要编造信息，只返回可验证的数据。""",
        "temperature": 0.3,
    },
}

# 行业关键词映射（用于自动检测行业）
INDUSTRY_KEYWORDS: dict[str, list[str]] = {
    "tech": ["软件", "AI", "人工智能", "云计算", "大数据", "互联网", "计算机", "算法", "区块链"],
    "finance": ["金融", "投资", "基金", "银行", "证券", "保险", "理财", "资产"],
    "medical": ["医疗", "医药", "生物科技", "健康", "医院", "器械"],
    "manufacturing": ["制造", "生产", "工业", "加工", "工厂", "机械", "自动化"],
    "education": ["教育", "培训", "学校", "课程", "在线学习"],
}


def detect_industry(keywords: list[str]) -> Optional[str]:
    """根据关键词自动检测行业"""
    if not keywords:
        return None
    text = "".join(keywords).lower()
    for industry, kws in INDUSTRY_KEYWORDS.items():
        if any(kw in text for kw in kws):
            return industry
    return None


def get_industry_prompt(industry: str, template_name: str) -> Optional[str]:
    """获取行业专用提示词"""
    prompts = INDUSTRY_PROMPTS.get(industry, {})
    return prompts.get(template_name)


def get_industry_temperature(industry: str) -> float:
    """获取行业对应温度"""
    prompts = INDUSTRY_PROMPTS.get(industry, {})
    return prompts.get("temperature", 0.3)
