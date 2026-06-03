"""
批量搜索 API
支持上传 CSV/Excel 文件进行批量搜索
"""

import io
import asyncio
from typing import Optional
from fastapi import APIRouter, UploadFile, File, Form, Request
from pydantic import BaseModel
from loguru import logger
import csv

from app.rate_limit import limiter

router = APIRouter()


class BatchStatusResponse(BaseModel):
    task_id: str
    status: str
    progress: float
    total_batches: int
    completed: int


@router.post("/")
@limiter.limit("5/minute")
async def batch_search(
    request: Request,
    file: UploadFile = File(...),
    keywords_column: str = Form("keywords"),
    location_column: Optional[str] = Form(None),
    industry_column: Optional[str] = Form(None),
):
    """
    批量搜索：上传 CSV 文件，每行一组关键词
    """
    if not file.filename or not file.filename.endswith((".csv", ".xlsx", ".xls")):
        return {"success": False, "message": "仅支持 CSV 或 Excel 文件"}

    content = await file.read()

    if len(content) > 10 * 1024 * 1024:
        return {"success": False, "message": "文件大小不能超过10MB"}

    if file.filename.endswith(".csv"):
        try:
            rows = _parse_csv(content, file.filename)
        except Exception:
            return {"success": False, "message": "文件解析失败，请检查格式"}
    else:
        # Excel 解析需要 openpyxl，暂时返回提示
        return {"success": False, "message": "Excel 文件需要安装 openpyxl，请使用 CSV 格式"}

    if not rows:
        return {"success": False, "message": "文件中没有有效数据"}

    return {
        "success": True,
        "message": f"已解析文件，共 {len(rows)} 组关键词",
        "total_batches": len(rows),
    }


def _parse_csv(content: bytes, filename: str) -> list[dict]:
    """解析 CSV 文件内容"""
    text = content.decode("utf-8-sig")  # 处理 BOM
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for row in reader:
        # 过滤空行：所有值都为空或只包含空格的行
        if any(v.strip() for v in row.values() if v):
            rows.append(row)
    return rows


@router.get("/{task_id}")
@limiter.limit("60/minute")
async def batch_status(request: Request, task_id: str):
    """查询批量搜索进度"""
    return {
        "success": False,
        "message": "任务队列尚未实现，敬请期待",
    }
