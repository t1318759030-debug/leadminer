"""
国际化 i18n 支持
支持中英文切换，可扩展其他语言
"""
from typing import Optional

TRANSLATIONS: dict[str, dict[str, str]] = {
    "zh": {
        "search.title": "搜索企业",
        "search.keywords": "关键词",
        "search.location": "地区",
        "search.industry": "行业",
        "search.submit": "开始搜索",
        "search.results": "搜索结果",
        "leads.title": "线索管理",
        "leads.kanban": "看板视图",
        "leads.export": "导出",
        "dashboard.title": "数据看板",
        "dashboard.total_companies": "企业总数",
        "dashboard.total_contacts": "联系人总数",
        "dashboard.verified": "已验证",
        "verify.score": "可信度评分",
        "verify.format": "格式验证",
        "verify.business": "工商验证",
        "verify.cross": "交叉验证",
        "error.not_found": "资源不存在",
        "error.unauthorized": "未授权",
        "error.forbidden": "权限不足",
        "error.server_error": "服务器内部错误",
        "success.saved": "保存成功",
        "success.deleted": "删除成功",
        "success.exported": "导出成功",
    },
    "en": {
        "search.title": "Search Companies",
        "search.keywords": "Keywords",
        "search.location": "Location",
        "search.industry": "Industry",
        "search.submit": "Search",
        "search.results": "Search Results",
        "leads.title": "Lead Management",
        "leads.kanban": "Kanban View",
        "leads.export": "Export",
        "dashboard.title": "Dashboard",
        "dashboard.total_companies": "Total Companies",
        "dashboard.total_contacts": "Total Contacts",
        "dashboard.verified": "Verified",
        "verify.score": "Trust Score",
        "verify.format": "Format Verification",
        "verify.business": "Business Verification",
        "verify.cross": "Cross Verification",
        "error.not_found": "Not Found",
        "error.unauthorized": "Unauthorized",
        "error.forbidden": "Forbidden",
        "error.server_error": "Internal Server Error",
        "success.saved": "Saved Successfully",
        "success.deleted": "Deleted Successfully",
        "success.exported": "Exported Successfully",
    },
}

_current_locale = "zh"


def set_locale(locale: str) -> None:
    global _current_locale
    if locale in TRANSLATIONS:
        _current_locale = locale


def get_locale() -> str:
    return _current_locale


def t(key: str, locale: Optional[str] = None) -> str:
    lang = locale or _current_locale
    return TRANSLATIONS.get(lang, {}).get(key, key)


def get_translations(locale: Optional[str] = None) -> dict[str, str]:
    lang = locale or _current_locale
    return TRANSLATIONS.get(lang, {})
