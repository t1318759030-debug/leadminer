"""企业对象公共转换工具"""

from app.models.company import Company


def company_to_dict(company: Company) -> dict:
    """将 Company 对象转为字典（完整字段）"""
    return {
        "id": company.id, "name": company.name, "industry": company.industry,
        "province": company.province, "city": company.city,
        "business_scope": company.business_scope,
        "registered_capital": company.registered_capital,
        "employee_count": company.employee_count,
    }


def company_to_profile_dict(company: Company) -> dict:
    """将 Company 对象转为画像字典（推荐引擎用）"""
    return {
        "industry": company.industry, "province": company.province,
        "city": company.city, "registered_capital": company.registered_capital,
        "business_scope": company.business_scope,
    }
