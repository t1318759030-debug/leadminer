"""
触达话术常量配置
行业定制提示词、触达序列配置、优化反馈映射
"""

INDUSTRY_PROMPTS: dict[str, dict[str, str]] = {
    "科技": {"pain_angle": "数字化转型、技术升级、效率提升", "value_prop": "技术驱动、降本增效"},
    "制造": {"pain_angle": "产能优化、供应链管理、质量控制", "value_prop": "精益生产、智能制造"},
    "金融": {"pain_angle": "风控合规、客户获取、数字化转型", "value_prop": "合规安全、智能风控"},
    "医疗": {"pain_angle": "合规监管、渠道管理、成本控制", "value_prop": "合规保障、渠道优化"},
    "教育": {"pain_angle": "招生获客、教学质量、运营效率", "value_prop": "智能教学、精准获客"},
    "贸易": {"pain_angle": "物流成本、汇率风险、库存管理", "value_prop": "供应链优化、风险管控"},
    "服务": {"pain_angle": "客户获取、成本控制、数字化转型", "value_prop": "精准获客、降本增效"},
    "农业": {"pain_angle": "市场波动、渠道建设、技术升级", "value_prop": "渠道赋能、技术驱动"},
}

DEFAULT_INDUSTRY_CONFIG = {"pain_angle": "效率提升、成本控制、业务增长", "value_prop": "降本增效、价值创造"}

SEQUENCE_CONFIGS: dict[str, list[dict]] = {
    "standard": [
        {"step": 1, "type": "email", "delay_days": 0, "label": "邮件首次触达"},
        {"step": 2, "type": "call", "delay_days": 3, "label": "电话跟进"},
        {"step": 3, "type": "wechat", "delay_days": 7, "label": "微信维系"},
    ],
    "aggressive": [
        {"step": 1, "type": "call", "delay_days": 0, "label": "电话首次触达"},
        {"step": 2, "type": "email", "delay_days": 1, "label": "邮件跟进"},
        {"step": 3, "type": "wechat", "delay_days": 3, "label": "微信维系"},
    ],
    "gentle": [
        {"step": 1, "type": "wechat", "delay_days": 0, "label": "微信破冰"},
        {"step": 2, "type": "email", "delay_days": 7, "label": "邮件详细介绍"},
        {"step": 3, "type": "call", "delay_days": 14, "label": "电话深度沟通"},
    ],
}

REFINE_FEEDBACK_MAP: dict[str, str] = {
    "too_long": "话术过长，请精简到原来的60%长度，保留核心价值点",
    "too_formal": "语气过于正式，请改用更亲切自然的表达方式",
    "too_generic": "内容太泛，请结合企业具体经营情况增加个性化细节",
    "missing_value_prop": "缺少明确的价值主张，请突出产品能带来的具体收益",
}
