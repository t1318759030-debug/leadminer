"""
子域名发现工具
借鉴 PentAGI 的 subfinder 思路，转化为"关联公司发现"功能

功能：
- 从一个主域名发现关联子域名
- 识别子公司/分支机构
- 通过 DNS 枚举和证书透明度日志发现
"""

import asyncio
import json
from typing import Optional
from loguru import logger

import httpx
from bs4 import BeautifulSoup

from app.tools.base import BaseTool, ToolResult, ToolType
from app.config import settings


class SubdomainFinderTool(BaseTool):
    """
    子域名发现工具

    参考 PentAGI 的 subfinder 思路：
    - 从证书透明度日志 (crt.sh) 发现子域名
    - 从搜索引擎发现关联域名
    - 通过 DNS 枚举补充发现

    商业转化：从一个公司域名发现整个集团的关联公司和子公司
    """

    name = "subdomain_finder"
    description = "从企业域名发现关联的子域名和子公司。通过证书透明度日志和搜索引擎，找出同一集团下的所有域名，帮助了解集团架构。"
    tool_type = ToolType.ANALYSIS

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "domain": {"type": "string", "description": "企业域名（如 tencent.com）"},
                "method": {
                    "type": "string",
                    "enum": ["crtsh", "dns", "all"],
                    "description": "发现方法：crtsh=证书透明度, dns=DNS枚举, all=全部",
                    "default": "all",
                },
            },
            "required": ["domain"],
        }

    async def execute(self, domain: str, method: str = "all", **kwargs) -> ToolResult:
        """发现子域名"""
        domain = domain.strip().lower()
        if domain.startswith("http"):
            from urllib.parse import urlparse
            domain = urlparse(domain).netloc
        if domain.startswith("www."):
            domain = domain[4:]

        all_subdomains: set[str] = set()

        if method in ("crtsh", "all"):
            crt_domains = await self._find_via_crtsh(domain)
            all_subdomains.update(crt_domains)

        if method in ("dns", "all"):
            dns_domains = await self._find_via_dns(domain)
            all_subdomains.update(dns_domains)

        # 分类
        result = {
            "domain": domain,
            "subdomains": sorted(all_subdomains),
            "count": len(all_subdomains),
            "categories": _classify_subdomains(all_subdomains, domain),
        }

        return ToolResult(success=True, data=result)

    async def _find_via_crtsh(self, domain: str) -> set[str]:
        """通过证书透明度日志发现（crt.sh）"""
        url = f"https://crt.sh/?q=%25.{domain}&output=json"
        headers = {"User-Agent": settings.USER_AGENT}

        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=20) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code != 200:
                    logger.warning(f"crt.sh 返回状态码: {resp.status_code}")
                    return set()

                # crt.sh 返回的 JSON 有时不标准，需要清洗
                raw = resp.text
                # 修复无效的 JSON（末尾逗号等问题）
                lines = raw.strip().split("\n")
                valid_json = "[" + ",".join(
                    line.rstrip(",").strip()
                    for line in lines
                    if line.strip() and line.strip() != ","
                ) + "]"

                try:
                    data = json.loads(valid_json)
                except json.JSONDecodeError:
                    logger.warning("crt.sh JSON 解析失败")
                    return set()

                domains = set()
                for entry in data:
                    name = entry.get("name_value", "")
                    for n in name.split("\n"):
                        n = n.strip().lower()
                        if n and n.endswith(domain):
                            domains.add(n)

                logger.info(f"crt.sh 发现 {len(domains)} 个子域名")
                return domains

        except Exception as e:
            logger.error(f"crt.sh 查询失败: {e}")
            return set()

    async def _find_via_dns(self, domain: str) -> set[str]:
        """通过常见子域名前缀枚举 + DNS 解析"""
        common_prefixes = [
            "www", "mail", "smtp", "ftp", "blog", "shop", "api",
            "admin", "dev", "test", "staging", "m", "mobile",
            "portal", "login", "sso", "app", "service",
            "crm", "oa", "erp", "hr", "finance",
            "news", "media", "static", "cdn", "img",
            "support", "help", "docs", "wiki",
            "mail2", "smtp2", "webmail", "owa",
        ]

        domains = set()
        # 加入主域名
        domains.add(domain)

        # 并发 DNS 查询
        tasks = []
        for prefix in common_prefixes:
            candidate = f"{prefix}.{domain}"
            tasks.append(_resolve_dns(candidate))

        results = await asyncio.gather(*tasks)
        for prefix, resolved in zip(common_prefixes, results):
            if resolved:
                domains.add(f"{prefix}.{domain}")

        logger.info(f"DNS 枚举发现 {len(domains)} 个子域名")
        return domains


async def _resolve_dns(hostname: str) -> bool:
    """尝试解析 DNS"""
    try:
        import socket
        socket.gethostbyname(hostname)
        return True
    except (socket.gaierror, socket.herror):
        return False


def _classify_subdomains(subdomains: set[str], main_domain: str) -> dict:
    """
    对子域名进行分类（商业情报转化）
    识别哪些可能是子公司、不同业务线等
    """
    categories = {
        "main": [],
        "email": [],
        "development": [],
        "business": [],
        "infrastructure": [],
        "other": [],
    }

    email_keywords = ["mail", "smtp", "webmail", "owa", "email"]
    dev_keywords = ["dev", "test", "staging", "api", "admin"]
    business_keywords = ["shop", "crm", "erp", "oa", "hr", "finance", "portal", "app", "service"]
    infra_keywords = ["cdn", "static", "img", "ftp", "dns", "monitor"]

    for sub in sorted(subdomains):
        prefix = sub.replace(f".{main_domain}", "").split(".")[0] if sub != main_domain else ""

        if not prefix or prefix == "www":
            categories["main"].append(sub)
        elif any(k in prefix for k in email_keywords):
            categories["email"].append(sub)
        elif any(k in prefix for k in dev_keywords):
            categories["development"].append(sub)
        elif any(k in prefix for k in business_keywords):
            categories["business"].append(sub)
        elif any(k in prefix for k in infra_keywords):
            categories["infrastructure"].append(sub)
        else:
            categories["other"].append(sub)

    return {k: v for k, v in categories.items() if v}
