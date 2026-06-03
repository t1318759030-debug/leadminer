"""触达话术提示词构建器

从 outreach_generator.py 提取的邮件、电话、微信话术提示词构建逻辑。
"""

from app.services.outreach_constants import INDUSTRY_PROMPTS, DEFAULT_INDUSTRY_CONFIG


def get_industry_prompt_config(industry: str | None) -> dict[str, str]:
    """获取行业定制提示词配置"""
    if not industry:
        return DEFAULT_INDUSTRY_CONFIG.copy()
    for key, config in INDUSTRY_PROMPTS.items():
        if key in industry:
            return config
    return DEFAULT_INDUSTRY_CONFIG.copy()


def build_email_prompt(company, contact, product_desc: str, tone: str, pain_points: list[str]) -> str:
    """构建邮件话术提示词"""
    contact_info = format_contact(contact)
    tone_desc = {"professional": "专业正式", "friendly": "友好亲切", "formal": "正式商务"}.get(tone, "专业正式")
    industry_cfg = get_industry_prompt_config(company.industry)
    pain_text = "、".join(pain_points[:5]) if pain_points else industry_cfg["pain_angle"]

    return (
        f"你是一个 B2B 销售邮件撰写专家。请根据以下信息撰写一封{tone_desc}的触达邮件：\n\n"
        f"目标企业：{company.name}\n"
        f"行业：{company.industry or '未知'}\n"
        f"地区：{company.province or ''}{company.city or ''}\n"
        f"经营范围：{company.business_scope or '未知'}\n"
        f"联系人：{contact_info}\n"
        f"产品/服务：{product_desc}\n"
        f"行业痛点切入角度：{pain_text}\n"
        f"价值主张方向：{industry_cfg['value_prop']}\n\n"
        f"要求：1. 个性化开头，提及对方行业或业务 2. 从痛点切入，引发共鸣 "
        f"3. 简洁有力，不超过300字 4. 明确行动号召\n"
        f"直接输出邮件内容，不要解释。"
    )


def build_call_prompt(company, contact, product_desc: str, pain_points: list[str]) -> str:
    """构建电话话术提示词"""
    contact_info = format_contact(contact)
    industry_cfg = get_industry_prompt_config(company.industry)
    pain_text = "、".join(pain_points[:5]) if pain_points else industry_cfg["pain_angle"]

    return (
        f"你是一个 B2B 电话销售话术专家。请根据以下信息生成电话话术：\n\n"
        f"目标企业：{company.name}\n"
        f"行业：{company.industry or '未知'}\n"
        f"经营范围：{company.business_scope or '未知'}\n"
        f"联系人：{contact_info}\n"
        f"产品/服务：{product_desc}\n"
        f"行业痛点切入角度：{pain_text}\n"
        f"价值主张方向：{industry_cfg['value_prop']}\n\n"
        f"要求：1. 开场白(15秒) 2. 痛点提问，引导对方思考 3. 产品价值，用数据说话 "
        f"4. 促进行动 5. 常见异议应对\n"
        f"直接输出话术内容，不要解释。"
    )


def build_wechat_prompt(company, contact, product_desc: str, pain_points: list[str]) -> str:
    """构建微信消息提示词"""
    contact_info = format_contact(contact)
    industry_cfg = get_industry_prompt_config(company.industry)
    pain_text = "、".join(pain_points[:3]) if pain_points else industry_cfg["pain_angle"]

    return (
        f"你是一个 B2B 微信沟通专家。请根据以下信息生成微信触达消息：\n\n"
        f"目标企业：{company.name}\n"
        f"行业：{company.industry or '未知'}\n"
        f"联系人：{contact_info}\n"
        f"产品/服务：{product_desc}\n"
        f"痛点切入：{pain_text}\n\n"
        f"要求：1. 简短友好 2. 价值导向，直击痛点 3. 自然引导对话 4. 不超过200字\n"
        f"直接输出消息内容，不要解释。"
    )


def format_contact(contact) -> str:
    """格式化联系人信息"""
    if not contact:
        return "未知"
    parts = [contact.name or "未知"]
    if contact.title:
        parts.append(contact.title)
    return "，".join(parts)
