"""
验证策略函数
从 verification.py 拆分：L1-L8 各级别验证逻辑
"""

from __future__ import annotations

import re


def verify_format(contact) -> dict:
    """L1: 格式验证"""
    issues = []

    if contact.phone:
        if re.match(r'^1[3-9]\d{9}$', contact.phone):
            pass
        elif re.match(r'^0\d{2,3}-?\d{7,8}$', contact.phone):
            pass
        else:
            issues.append(f"电话格式异常: {contact.phone}")
    else:
        issues.append("无电话号码")

    if contact.email:
        if re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', contact.email):
            pass
        else:
            issues.append(f"邮箱格式异常: {contact.email}")

    return {
        "pass": len(issues) == 0,
        "detail": "; ".join(issues) if issues else "格式验证通过",
    }


def verify_business(company) -> dict:
    """L2: 工商交叉验证（检查企业是否有工商登记）"""
    if not company:
        return {"pass": False, "detail": "未找到关联企业"}

    score = 0
    details = []

    if company.unified_credit_code:
        score += 1
        details.append("有统一社会信用代码")

    if company.legal_person:
        score += 1
        details.append("有法定代表人")

    if company.address:
        score += 1
        details.append("有注册地址")

    if company.status and company.status in ["存续", "在业"]:
        score += 1
        details.append(f"经营状态正常: {company.status}")

    return {
        "pass": score >= 2,
        "detail": f"工商验证得分 {score}/4: {'; '.join(details)}",
    }


def verify_cross_platform(data_sources: list) -> dict:
    """L3: 多平台交叉验证（数据来源是否来自多个平台）"""
    platforms = set(s.platform for s in data_sources)

    if len(platforms) >= 2:
        return {
            "pass": True,
            "detail": f"来自 {len(platforms)} 个平台: {', '.join(platforms)}",
        }
    else:
        return {
            "pass": False,
            "detail": f"仅来自 {len(platforms)} 个平台: {', '.join(platforms) if platforms else '无'}",
        }


def verify_domain(contact, company) -> dict:
    """L4: 域名匹配（邮箱域名是否与企业网站匹配）"""
    if not contact.email:
        return {"pass": False, "detail": "无邮箱"}

    if not company or not company.website:
        return {"pass": False, "detail": "无企业网站"}

    email_domain = contact.email.split("@")[-1].lower()

    website = company.website.lower()
    for prefix in ["http://", "https://", "www."]:
        website = website.replace(prefix, "")
    website_domain = website.split("/")[0]

    if email_domain in website_domain or website_domain in email_domain:
        return {
            "pass": True,
            "detail": f"邮箱域名 {email_domain} 与网站 {website_domain} 匹配",
        }

    return {
        "pass": False,
        "detail": f"邮箱域名 {email_domain} 与网站 {website_domain} 不匹配",
    }


def verify_phone_format(contact) -> dict:
    """L5: 号码格式检测（基于规则，非实际拨打）"""
    if not contact.phone:
        return {"pass": False, "detail": "无电话号码"}

    phone = contact.phone.strip()

    if re.match(r'^1[3-9]\d{9}$', phone):
        virtual_prefixes = ["170", "171", "162", "165", "167"]
        if phone[:3] in virtual_prefixes:
            return {
                "pass": False,
                "detail": f"虚拟运营商号段: {phone[:3]}",
            }
        return {
            "pass": True,
            "detail": f"手机号格式正常: {phone[:3]}****{phone[7:]}",
        }

    if re.match(r'^0\d{2,3}-?\d{7,8}$', phone):
        return {
            "pass": True,
            "detail": f"座机格式正常: {phone}",
        }

    return {
        "pass": False,
        "detail": f"号码格式无法识别: {phone}",
    }


def verify_business_scope(company) -> dict:
    """L7: 经营范围匹配度"""
    if not company:
        return {"pass": False, "detail": "无关联企业信息"}

    if not company.business_scope:
        return {"pass": False, "detail": "无经营范围信息"}

    scope = company.business_scope.strip()
    if not scope:
        return {"pass": False, "detail": "经营范围为空"}

    meaningful_keywords = [
        "开发", "生产", "销售", "服务", "技术", "制造",
        "加工", "经营", "咨询", "设计", "研发", "培训",
        "安装", "维修", "进出口",
    ]
    has_meaningful = any(kw in scope for kw in meaningful_keywords)

    if has_meaningful:
        return {
            "pass": True,
            "detail": f"经营范围包含实质性业务描述（{len(scope)}字）",
        }
    return {
        "pass": False,
        "detail": "经营范围缺少实质性业务描述",
    }


async def verify_website_async(company) -> dict:
    """L8: 官网验证（异步版本，使用共享 httpx.AsyncClient）"""
    if not company:
        return {"pass": False, "detail": "无关联企业信息"}

    if not company.website:
        return {"pass": False, "detail": "无企业网站"}

    url = company.website.strip()
    if not url:
        return {"pass": False, "detail": "网站地址为空"}

    if not url.startswith("http"):
        url = f"https://{url}"

    from app.middleware import is_private_url

    if is_private_url(url):
        return {"pass": False, "detail": "SSRF 防护: 跳过私有地址"}

    try:
        import httpx
        from bs4 import BeautifulSoup
        from app.adapters.registry import registry

        client = registry.get_shared_client()
        use_shared = client is not None and not getattr(client, "is_closed", True)

        if use_shared:
            resp = await client.get(url, timeout=10.0)
        else:
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as fallback:
                resp = await fallback.get(url)

        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "lxml")
            title = soup.title.get_text(strip=True) if soup.title else ""

            company_name = company.name or ""
            if company_name and len(company_name) >= 4:
                name_prefix = company_name[:4]
                if name_prefix in title or name_prefix in resp.text[:2000]:
                    return {
                        "pass": True,
                        "detail": "网站可访问，页面包含公司名称",
                    }
                return {
                    "pass": True,
                    "detail": "网站可访问（HTTP 200），但页面未包含公司名称",
                }
            return {
                "pass": True,
                "detail": "网站可访问（HTTP 200）",
            }
        return {
            "pass": False,
            "detail": f"网站返回 HTTP {resp.status_code}",
        }
    except Exception as e:
        return {
            "pass": False,
            "detail": f"网站访问失败: {str(e)[:100]}",
        }
