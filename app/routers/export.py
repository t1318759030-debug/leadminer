"""
导出 API 路由
支持 CSV 和 Excel 导出
"""

import csv
import io
from typing import Optional
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from loguru import logger
from sqlalchemy.orm import joinedload

from app.database import SessionLocal
from app.models.company import Company
from app.models.contact import Contact
from app.models.lead_stage import LeadStage
from app.rate_limit import limiter

router = APIRouter()


@router.get("/csv")
@limiter.limit("10/minute")
async def export_csv(request: Request, stage: Optional[str] = None):
    """导出 CSV"""
    db = SessionLocal()
    try:
        query = db.query(Company)

        if stage:
            company_ids = [
                ls.company_id for ls in db.query(LeadStage).filter(LeadStage.stage == stage).all()
            ]
            query = query.filter(Company.id.in_(company_ids))

        companies = query.options(joinedload(Company.contacts)).order_by(Company.created_at.desc()).all()

        output = io.StringIO()
        output.write('\ufeff')
        writer = csv.writer(output)

        # 写入表头
        headers = [
            "企业名称", "统一社会信用代码", "所属行业", "地址", "法定代表人",
            "注册资本", "经营状态", "成立日期", "经营范围", "电话", "邮箱",
            "网站", "数据来源", "线索评分",
        ]
        writer.writerow(headers)

        # 写入数据
        for company in companies:
            phone = ""
            email = ""
            if company.contacts:
                phone = company.contacts[0].phone or ""
                email = company.contacts[0].email or ""

            writer.writerow([
                company.name,
                company.unified_credit_code or "",
                company.industry or "",
                company.address or "",
                company.legal_person or "",
                company.registered_capital or "",
                company.status or "",
                company.establishment_date or "",
                company.business_scope or "",
                phone,
                email,
                company.website or "",
                company.source_platform or "",
                company.lead_score or 0,
            ])

        output.seek(0)

        # 返回文件
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=leads.csv"},
        )
    finally:
        db.close()


@router.get("/excel")
@limiter.limit("10/minute")
async def export_excel(request: Request, stage: Optional[str] = None):
    """导出 Excel"""
    try:
        from openpyxl import Workbook
    except ImportError:
        return {"success": False, "message": "未安装 openpyxl，请运行 pip install openpyxl"}

    db = SessionLocal()
    try:
        query = db.query(Company)

        if stage:
            company_ids = [
                ls.company_id for ls in db.query(LeadStage).filter(LeadStage.stage == stage).all()
            ]
            query = query.filter(Company.id.in_(company_ids))

        companies = query.options(joinedload(Company.contacts)).order_by(Company.created_at.desc()).all()

        wb = Workbook()
        ws = wb.active
        ws.title = "企业线索"

        # 写入表头
        headers = [
            "企业名称", "统一社会信用代码", "所属行业", "地址", "法定代表人",
            "注册资本", "经营状态", "成立日期", "经营范围", "电话", "邮箱",
            "网站", "数据来源", "线索评分",
        ]
        ws.append(headers)

        # 设置表头样式
        for cell in ws[1]:
            cell.font = cell.font.copy(bold=True)

        # 写入数据
        for company in companies:
            phone = ""
            email = ""
            if company.contacts:
                phone = company.contacts[0].phone or ""
                email = company.contacts[0].email or ""

            ws.append([
                company.name,
                company.unified_credit_code or "",
                company.industry or "",
                company.address or "",
                company.legal_person or "",
                company.registered_capital or "",
                company.status or "",
                company.establishment_date or "",
                company.business_scope or "",
                phone,
                email,
                company.website or "",
                company.source_platform or "",
                company.lead_score or 0,
            ])

        # 调整列宽
        for col in ws.columns:
            max_length = 0
            col_letter = col[0].column_letter
            for cell in col:
                if cell.value:
                    max_length = max(max_length, len(str(cell.value)))
            ws.column_dimensions[col_letter].width = min(max_length + 2, 50)

        # 保存到内存
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=leads.xlsx"},
        )
    finally:
        db.close()
