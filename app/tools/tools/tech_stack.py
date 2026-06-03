"""
网站技术栈检测工具
借鉴 PentAGI 的 nmap 端口扫描思想，但转化为"商业情报"用途

功能：
- 检测网站使用的技术栈（框架、CMS、CDN、分析工具）
- 识别公司邮箱系统
- 检测 CRM/客服系统集成
"""

import re
from typing import Optional
from loguru import logger

import httpx
from bs4 import BeautifulSoup

from app.tools.base import BaseTool, ToolResult, ToolType


class TechStackTool(BaseTool):
    """
    网站技术栈检测工具

    参考 PentAGI 的 nmap 思路：
    - 不扫描端口（商业场景不需要）
    - 而是通过 HTTP 响应头、HTML 源码特征识别技术栈
    - 识别 CMS、框架、CDN、分析工具等
    """

    name = "tech_stack_detect"
    description = "检测企业网站使用的技术栈，包括CMS、前端框架、CDN、分析工具、邮箱系统等。用于了解目标公司的技术基础设施。"
    tool_type = ToolType.ANALYSIS

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "企业网站URL"},
                "deep_scan": {"type": "boolean", "description": "是否深度扫描（更慢但更准确）", "default": False},
            },
            "required": ["url"],
        }

    async def execute(self, url: str, deep_scan: bool = False, **kwargs) -> ToolResult:
        """检测技术栈"""
        if not url.startswith("http"):
            url = "https://" + url

        result = {
            "url": url,
            "cms": None,
            "frontend": [],
            "analytics": [],
            "cdn": None,
            "email_system": None,
            "crm_system": None,
            "server": None,
            "language": None,
            "confidence": 0,
        }

        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=15) as client:
                resp = await client.get(url)
                resp.raise_for_status()

                # 分析响应头
                headers = resp.headers
                result["server"] = _detect_server(headers)
                result["language"] = _detect_language(headers)
                result["cdn"] = _detect_cdn(headers)

                # 分析 HTML 内容
                if "text/html" in resp.headers.get("content-type", ""):
                    soup = BeautifulSoup(resp.text, "html.parser")
                    html_lower = resp.text.lower()

                    # CMS 检测
                    result["cms"] = _detect_cms(soup, html_lower)

                    # 前端框架检测
                    result["frontend"] = _detect_frontend(html_lower)

                    # 分析工具检测
                    result["analytics"] = _detect_analytics(html_lower)

                    # 邮箱系统检测
                    if deep_scan:
                        result["email_system"] = await _detect_email_system(url, client)
                        result["crm_system"] = _detect_crm(html_lower)

                # 置信度评分
                detections = sum(1 for v in result.values() if v and v not in (0, [], None, ""))
                result["confidence"] = min(detections * 15, 100)

            return ToolResult(success=True, data=result)

        except Exception as e:
            logger.error(f"技术栈检测失败: {e}")
            return ToolResult(success=False, error=str(e))


def _detect_server(headers: dict) -> Optional[str]:
    """检测 Web 服务器"""
    server = headers.get("server", "").lower()
    if "nginx" in server:
        return "Nginx"
    if "apache" in server:
        return "Apache"
    if "iis" in server or "microsoft" in server:
        return "IIS"
    if "cloudflare" in server:
        return "Cloudflare"
    return server if server else None


def _detect_language(headers: dict) -> Optional[str]:
    """检测后端语言"""
    powered_by = headers.get("x-powered-by", "").lower()
    if "php" in powered_by:
        return "PHP"
    if "express" in powered_by:
        return "Node.js/Express"
    if "asp.net" in powered_by:
        return "ASP.NET"
    if "django" in powered_by:
        return "Python/Django"
    if "flask" in powered_by:
        return "Python/Flask"
    if "fastapi" in powered_by:
        return "Python/FastAPI"
    return powered_by if powered_by else None


def _detect_cdn(headers: dict) -> Optional[str]:
    """检测 CDN"""
    cf_ray = headers.get("cf-ray", "")
    if cf_ray:
        return "Cloudflare"
    via = headers.get("via", "").lower()
    if "cloudfront" in via:
        return "AWS CloudFront"
    if "aliyun" in via or "alibaba" in headers.get("x-cache", "").lower():
        return "阿里云CDN"
    return None


def _detect_cms(soup: BeautifulSoup, html: str) -> Optional[str]:
    """检测 CMS"""
    # WordPress
    if soup.select_one('meta[name="generator"][content*="WordPress"]'):
        return "WordPress"
    if "/wp-content/" in html or "/wp-includes/" in html:
        return "WordPress"

    # Joomla
    if 'content="Joomla!' in html:
        return "Joomla"

    # Drupal
    if soup.select_one('meta[name="generator"][content*="Drupal"]'):
        return "Drupal"

    # Shopify
    if "myshopify.com" in html or "shopify" in html:
        return "Shopify"

    # 织梦
    if "dedecms" in html:
        return "DedeCMS"

    # 帝国CMS
    if "empirecms" in html:
        return "EmpireCMS"

    return None


def _detect_frontend(html: str) -> list[str]:
    """检测前端框架"""
    frameworks = []
    if 'react' in html or 'reactdom' in html or '__react' in html:
        frameworks.append("React")
    if 'vue' in html and ('__vue__' in html or 'vue-router' in html):
        frameworks.append("Vue.js")
    if 'angular' in html and ('ng-app' in html or 'ng-include' in html):
        frameworks.append("Angular")
    if 'jquery' in html:
        frameworks.append("jQuery")
    if 'bootstrap' in html:
        frameworks.append("Bootstrap")
    if 'tailwind' in html:
        frameworks.append("Tailwind CSS")
    return frameworks


def _detect_analytics(html: str) -> list[str]:
    """检测分析工具"""
    tools = []
    if 'google-analytics' in html or 'gtag(' in html or 'ga(' in html:
        tools.append("Google Analytics")
    if 'baidu-analytics' in html or 'hm.baidu' in html:
        tools.append("百度统计")
    if 'hotjar' in html:
        tools.append("Hotjar")
    if 'facebook.com/tr' in html:
        tools.append("Meta Pixel")
    if 'gtm.js' in html:
        tools.append("Google Tag Manager")
    return tools


async def _detect_email_system(url: str, client: httpx.AsyncClient) -> Optional[str]:
    """检测邮箱系统（通过常见路径）"""
    email_paths = [
        "/mail", "/webmail", "/owa", "/email",
        "/wp-login.php",  # WordPress 通常有邮箱
    ]
    for path in email_paths:
        try:
            resp = await client.get(url.rstrip("/") + path, timeout=5)
            if resp.status_code == 200:
                html = resp.text.lower()
                if "outlook" in html or "owa" in html:
                    return "Microsoft Exchange/OWA"
                if "roundcube" in html:
                    return "Roundcube"
        except Exception:
            continue
    return None


def _detect_crm(html: str) -> Optional[str]:
    """检测 CRM 系统"""
    if "salesforce" in html or "visualforce" in html:
        return "Salesforce"
    if "hubspot" in html:
        return "HubSpot"
    if "zoho" in html:
        return "Zoho CRM"
    if "纷享销客" in html or "fxiaoke" in html:
        return "纷享销客"
    if "销售易" in html or "xiaoshouyi" in html:
        return "销售易"
    return None
