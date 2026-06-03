"""行业分类体系

提供行业别名映射、行业分组、标准化和相似度计算。
当前 recommendation.py 中行业匹配只做精确比较，
本模块支持别名归一化和分组级别的模糊匹配。
"""

INDUSTRY_ALIASES: dict[str, str] = {
    "软件开发": "软件和信息技术服务业",
    "软件": "软件和信息技术服务业",
    "IT": "信息传输、软件和信息技术服务业",
    "互联网": "信息传输、软件和信息技术服务业",
    "电子商务": "信息传输、软件和信息技术服务业",
    "电子信息": "信息传输、软件和信息技术服务业",
    "通信": "信息传输、软件和信息技术服务业",
    "机械制造": "制造业",
    "汽车制造": "制造业",
    "食品加工": "制造业",
    "纺织": "制造业",
    "化工": "制造业",
    "钢铁": "制造业",
    "建材": "制造业",
    "银行": "金融业",
    "证券": "金融业",
    "保险": "金融业",
    "基金": "金融业",
    "投资": "金融业",
    "医疗": "卫生和社会工作",
    "医药": "卫生和社会工作",
    "医疗器械": "卫生和社会工作",
    "生物技术": "卫生和社会工作",
    "教育": "教育",
    "培训": "教育",
    "外贸": "批发和零售业",
    "零售": "批发和零售业",
    "批发": "批发和零售业",
    "物流": "交通运输、仓储和邮政业",
    "运输": "交通运输、仓储和邮政业",
    "房地产": "房地产业",
    "建筑": "建筑业",
    "餐饮": "住宿和餐饮业",
    "酒店": "住宿和餐饮业",
    "农业": "农、林、牧、渔业",
    "环保": "水利、环境和公共设施管理业",
    "咨询": "租赁和商务服务业",
    "广告": "租赁和商务服务业",
    "人力资源": "租赁和商务服务业",
}

INDUSTRY_GROUPS: dict[str, list[str]] = {
    "科技组": [
        "信息传输、软件和信息技术服务业",
        "软件和信息技术服务业",
        "科学研究和技术服务业",
    ],
    "制造组": [
        "制造业",
    ],
    "金融组": [
        "金融业",
    ],
    "医疗组": [
        "卫生和社会工作",
    ],
    "教育组": [
        "教育",
    ],
    "贸易组": [
        "批发和零售业",
        "交通运输、仓储和邮政业",
    ],
    "服务组": [
        "租赁和商务服务业",
        "住宿和餐饮业",
        "房地产业",
        "建筑业",
        "水利、环境和公共设施管理业",
    ],
    "农业组": [
        "农、林、牧、渔业",
    ],
}

_GROUP_INDEX: dict[str, str] = {}
for _group, _industries in INDUSTRY_GROUPS.items():
    for _ind in _industries:
        _GROUP_INDEX[_ind] = _group


def normalize_industry(industry: str) -> str:
    """标准化行业名称

    先查别名映射，再尝试子串匹配，最后返回原值。

    Args:
        industry: 原始行业名称

    Returns:
        标准化后的行业名称
    """
    if not industry or not industry.strip():
        return ""

    industry = industry.strip()

    if industry in INDUSTRY_ALIASES:
        return INDUSTRY_ALIASES[industry]

    if industry in _GROUP_INDEX:
        return industry

    for alias, standard in INDUSTRY_ALIASES.items():
        if len(alias) >= 2 and (alias in industry or industry in alias):
            return standard

    return industry


def get_industry_group(industry: str) -> str | None:
    """获取行业所属分组

    Args:
        industry: 行业名称（原始或标准化均可）

    Returns:
        分组名称，如 "科技组"、"制造组" 等；无法识别返回 None
    """
    if not industry:
        return None

    normalized = normalize_industry(industry)
    return _GROUP_INDEX.get(normalized)


def industry_similarity(industry_a: str, industry_b: str) -> float:
    """计算两个行业的相似度（0-1）

    规则：
    - 完全相同（标准化后）→ 1.0
    - 同组不同名 → 0.6
    - 跨组 → 0.1

    Args:
        industry_a: 行业名称 A
        industry_b: 行业名称 B

    Returns:
        0-1 的相似度分数
    """
    if not industry_a or not industry_b:
        return 0.0

    norm_a = normalize_industry(industry_a)
    norm_b = normalize_industry(industry_b)

    if norm_a == norm_b:
        return 1.0

    group_a = _GROUP_INDEX.get(norm_a)
    group_b = _GROUP_INDEX.get(norm_b)

    if group_a and group_b and group_a == group_b:
        return 0.6

    return 0.1
