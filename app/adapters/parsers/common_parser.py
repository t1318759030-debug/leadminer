"""
通用信息提取函数
从 HTML/文本中提取电话、邮箱、地址、法人等字段
被天眼查、企查查等适配器共用
"""

import re
from typing import Optional


def extract_phone(text: str) -> str:
    """从文本中提取手机号或座机号"""
    # 手机号优先
    m = re.search(r'1[3-9]\d{9}', text)
    if m:
        return m.group()
    # 座机号
    m = re.search(r'0\d{2,3}[-\s]?\d{7,8}', text)
    if m:
        return m.group()
    return ""


def extract_email(text: str) -> str:
    """从文本中提取邮箱"""
    m = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
    return m.group() if m else ""


def extract_address(text: str) -> str:
    """从文本中提取地址"""
    # 策略1：地址关键词后跟随
    m = re.search(
        r'(?:地址[：:]?\s*|位于\s*|坐落于\s*)([一-龥\d][一-龥\d路街道号楼层室弄巷大道广场村园区大厦幢座栋]+)',
        text,
    )
    if m:
        addr = m.group(1).strip()
        if "有限公司" not in addr and "股份" not in addr and len(addr) > 5:
            return addr
    # 策略2：省市区开头 + 道路门牌
    m = re.search(
        r'([一-龥]{2,}(?:省|市|区|县|镇)[一-龥\d]*?(?:路|街|号|栋|层|室|弄|巷|大道|广场)[一-龥\d]*)',
        text,
    )
    if m:
        addr = m.group(1).strip()
        if "有限公司" not in addr and "股份" not in addr and len(addr) > 5:
            return addr
    return ""


def extract_legal_person(text: str) -> str:
    """提取法定代表人姓名"""
    m = re.search(r'法定代表人[：:]\s*([一-龥]{2,4})', text)
    return m.group(1) if m else ""


def extract_capital(text: str) -> str:
    """提取注册资本"""
    m = re.search(r'注册资本[：:]\s*([\d,.]+\s*(?:万)?元)', text)
    return m.group(1) if m else ""


def extract_date(text: str) -> str:
    """提取成立日期"""
    m = re.search(r'(?:成立日期[：:]?\s*)?(\d{4}[-/]\d{1,2}[-/]\d{1,2})', text)
    return m.group(1) if m else ""


def extract_status(text: str) -> str:
    """提取经营状态"""
    for s in ["存续", "在业", "注销", "吊销", "迁出"]:
        if s in text:
            return s
    return ""


def extract_company_names(text: str) -> list[str]:
    """从文本中提取所有可能的公司名称"""
    # 匹配完整的公司名称（以有限公司或股份有限公司结尾，非贪婪匹配）
    pattern = r'([一-龥\d][一-龥\d\w]{1,36}?(?:股份有限公司|有限公司))'
    companies = re.findall(pattern, text)

    skip = [
        "国家企业", "全国企业", "工商行政", "信用信息", "促进", "商会",
        "天眼查", "企查查", "爱企查", "搜索引擎", "信息科技有限公司",
        "数据科技有限公司", "网络科技有限公司",
    ]
    # 排除连接词开头
    skip_prefixes = ["和", "与", "及", "或", "的", "在", "于", "为", "以"]

    seen = set()
    result = []
    for name in companies:
        name = name.strip()
        if name in seen:
            continue
        # 长度检查（不含后缀至少4个字符）
        name_core = name.replace("股份有限公司", "").replace("有限公司", "")
        if len(name_core) < 4:
            continue
        # 排除连接词开头（去掉连接词后保留剩余部分）
        for p in skip_prefixes:
            if name.startswith(p):
                name = name[len(p):]
                break
        if not name:
            continue
        if any(s in name for s in skip):
            continue
        seen.add(name)
        result.append(name)
    return result
