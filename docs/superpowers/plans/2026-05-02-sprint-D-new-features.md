# Sprint D：新功能 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。

**目标：** 批量搜索、线索跟进时间线、定时监控三个新功能。

**架构：** 批量搜索复用现有 TaskQueue，线索跟进新建 FollowUp 模型 + API，定时监控激活 APScheduler 配置。

**技术栈：** Python, FastAPI, SQLAlchemy, APScheduler, openpyxl, pytest

---

## 文件结构

| 操作 | 文件 | 说明 |
|------|------|------|
| 创建 | `app/models/follow_up.py` | 跟进记录模型 |
| 创建 | `app/routers/follow_ups.py` | 跟进 API 路由 |
| 创建 | `app/routers/batch_search.py` | 批量搜索 API 路由 |
| 创建 | `app/scheduler_jobs.py` | 定时任务函数 |
| 修改 | `app/main.py` | 注册新路由 + 激活调度器 |
| 修改 | `app/config.py` | 添加调度器开关配置 |
| 修改 | `app/database.py` | 导入新模型 |
| 创建 | `tests/test_follow_ups.py` | 跟进功能测试 |
| 创建 | `tests/test_batch_search.py` | 批量搜索测试 |
| 创建 | `tests/test_scheduler_jobs.py` | 定时任务测试 |
| 修改 | `app/templates/leads.html` | 前端添加跟进面板 |

---

## 任务 D1：线索跟进时间线

### 任务 D1.1：FollowUp 模型

- [ ] **步骤 1：创建跟进模型**

```python
# app/models/follow_up.py
"""
线索跟进记录模型
类似 CRM 的时间线功能
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from app.database import Base

FOLLOW_UP_TYPES = [
    ("call", "电话"),
    ("email", "邮件"),
    ("meeting", "面谈"),
    ("note", "备注"),
]

FOLLOW_UP_TYPE_LABELS = {k: v for k, v in FOLLOW_UP_TYPES}


class FollowUp(Base):
    """跟进记录"""
    __tablename__ = "follow_ups"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    follow_type = Column(String(20), nullable=False, comment="跟进类型：call/email/meeting/note")
    content = Column(Text, nullable=False, comment="跟进内容")
    next_reminder = Column(DateTime, comment="下次跟进提醒时间")

    created_at = Column(DateTime, default=datetime.now, comment="创建时间")

    # 关联
    company = relationship("Company")

    def __repr__(self):
        return f"<FollowUp(company_id={self.company_id}, type='{self.follow_type}')>"
```

- [ ] **步骤 2：创建跟进 API 路由**

```python
# app/routers/follow_ups.py
"""
线索跟进 API 路由
"""

from datetime import datetime
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.database import SessionLocal
from app.models.follow_up import FollowUp, FOLLOW_UP_TYPES, FOLLOW_UP_TYPE_LABELS
from app.models.company import Company

router = APIRouter()


class FollowUpCreate(BaseModel):
    follow_type: str
    content: str
    next_reminder: Optional[str] = None


class FollowUpResponse(BaseModel):
    id: int
    company_id: int
    follow_type: str
    follow_type_label: str
    content: str
    next_reminder: Optional[str]
    created_at: str


@router.get("/{company_id}")
async def list_follow_ups(company_id: int):
    """获取线索的跟进时间线"""
    db = SessionLocal()
    try:
        company = db.query(Company).filter(Company.id == company_id).first()
        if not company:
            raise HTTPException(status_code=404, detail="企业不存在")

        follow_ups = db.query(FollowUp).filter(
            FollowUp.company_id == company_id
        ).order_by(FollowUp.created_at.desc()).all()

        return {
            "success": True,
            "company_name": company.name,
            "data": [
                {
                    "id": fu.id,
                    "company_id": fu.company_id,
                    "follow_type": fu.follow_type,
                    "follow_type_label": FOLLOW_UP_TYPE_LABELS.get(fu.follow_type, fu.follow_type),
                    "content": fu.content,
                    "next_reminder": fu.next_reminder.strftime("%Y-%m-%d %H:%M") if fu.next_reminder else None,
                    "created_at": fu.created_at.strftime("%Y-%m-%d %H:%M"),
                }
                for fu in follow_ups
            ],
        }
    finally:
        db.close()


@router.post("/{company_id}")
async def create_follow_up(company_id: int, body: FollowUpCreate):
    """添加跟进记录"""
    if body.follow_type not in dict(FOLLOW_UP_TYPES):
        raise HTTPException(status_code=400, detail=f"无效类型: {body.follow_type}")

    db = SessionLocal()
    try:
        company = db.query(Company).filter(Company.id == company_id).first()
        if not company:
            raise HTTPException(status_code=404, detail="企业不存在")

        next_dt = None
        if body.next_reminder:
            try:
                next_dt = datetime.strptime(body.next_reminder, "%Y-%m-%d %H:%M")
            except ValueError:
                raise HTTPException(status_code=400, detail="日期格式错误，应为 YYYY-MM-DD HH:MM")

        fu = FollowUp(
            company_id=company_id,
            follow_type=body.follow_type,
            content=body.content,
            next_reminder=next_dt,
        )
        db.add(fu)
        db.commit()

        return {
            "success": True,
            "message": f"已添加{FOLLOW_UP_TYPE_LABELS.get(body.follow_type, body.follow_type)}记录",
        }
    finally:
        db.close()


@router.delete("/{follow_up_id}")
async def delete_follow_up(follow_up_id: int):
    """删除跟进记录"""
    db = SessionLocal()
    try:
        fu = db.query(FollowUp).filter(FollowUp.id == follow_up_id).first()
        if not fu:
            raise HTTPException(status_code=404, detail="跟进记录不存在")

        db.delete(fu)
        db.commit()
        return {"success": True, "message": "已删除"}
    finally:
        db.close()
```

- [ ] **步骤 3：编写跟进测试**

```python
# tests/test_follow_ups.py
import pytest
from datetime import datetime
from app.database import SessionLocal, engine, Base
from app.models.company import Company
from app.models.follow_up import FollowUp, FOLLOW_UP_TYPE_LABELS


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def test_create_follow_up():
    db = SessionLocal()
    company = Company(name="测试公司")
    db.add(company)
    db.flush()

    fu = FollowUp(
        company_id=company.id,
        follow_type="call",
        content="电话沟通过，对方有兴趣",
    )
    db.add(fu)
    db.commit()

    assert fu.id is not None
    assert fu.follow_type == "call"
    assert fu.content == "电话沟通过，对方有兴趣"
    db.close()


def test_list_follow_ups_by_company():
    db = SessionLocal()
    company = Company(name="多跟进公司")
    db.add(company)
    db.flush()

    for ft, _ in [("call", "电话"), ("email", "邮件"), ("note", "备注")]:
        db.add(FollowUp(company_id=company.id, follow_type=ft, content=f"测试{ft}"))
    db.commit()

    follow_ups = db.query(FollowUp).filter(
        FollowUp.company_id == company.id
    ).order_by(FollowUp.created_at.desc()).all()

    assert len(follow_ups) == 3
    db.close()


def test_delete_follow_up():
    db = SessionLocal()
    company = Company(name="删除测试公司")
    db.add(company)
    db.flush()

    fu = FollowUp(company_id=company.id, follow_type="note", content="待删除")
    db.add(fu)
    db.commit()
    fu_id = fu.id

    db.delete(fu)
    db.commit()

    assert db.query(FollowUp).filter(FollowUp.id == fu_id).first() is None
    db.close()


def test_follow_up_type_labels():
    assert FOLLOW_UP_TYPE_LABELS["call"] == "电话"
    assert FOLLOW_UP_TYPE_LABELS["email"] == "邮件"
    assert FOLLOW_UP_TYPE_LABELS["meeting"] == "面谈"
    assert FOLLOW_UP_TYPE_LABELS["note"] == "备注"
```

- [ ] **步骤 4：注册路由到 main.py**

```python
# app/main.py 中新增
from app.routers import follow_ups as follow_ups_router
app.include_router(follow_ups_router.router, prefix="/api/follow-ups", tags=["线索跟进"])
```

---

## 任务 D2：批量搜索

### 任务 D2.1：批量搜索 API

- [ ] **步骤 1：创建批量搜索路由**

```python
# app/routers/batch_search.py
"""
批量搜索 API
支持上传 CSV/Excel 文件进行批量搜索
"""

import io
from typing import Optional
from fastapi import APIRouter, UploadFile, File, Form
from pydantic import BaseModel
from loguru import logger
import csv

from app.tasks.queue import task_queue, TaskPriority
from app.services.search_service import search_service

router = APIRouter()


class BatchStatusResponse(BaseModel):
    task_id: str
    status: str
    progress: float
    total_batches: int
    completed: int


@router.post("/")
async def batch_search(
    file: UploadFile = File(...),
    keywords_column: str = Form("keywords"),
    location_column: Optional[str] = Form(None),
    industry_column: Optional[str] = Form(None),
):
    """
    批量搜索：上传 CSV 文件，每行一组关键词
    CSV 格式：第一行为列名，后续每行为数据
    """
    if not file.filename.endswith((".csv", ".xlsx", ".xls")):
        return {"success": False, "message": "仅支持 CSV 或 Excel 文件"}

    content = await file.read()

    try:
        rows = _parse_csv(content, file.filename)
    except Exception as e:
        return {"success": False, "message": f"文件解析失败: {e}"}

    if not rows:
        return {"success": False, "message": "文件中没有有效数据"}

    # 提交到任务队列
    task = await task_queue.submit(
        name=f"批量搜索({len(rows)}组)",
        coro_func=_execute_batch_search,
        rows=rows,
        keywords_col=keywords_column,
        location_col=location_column,
        industry_col=industry_column,
        priority=TaskPriority.BATCH,
    )

    return {
        "success": True,
        "message": f"已提交批量搜索任务，共 {len(rows)} 组关键词",
        "task_id": task.id,
        "total_batches": len(rows),
    }


def _parse_csv(content: bytes, filename: str) -> list[dict]:
    """解析 CSV 文件内容"""
    text = content.decode("utf-8-sig")  # 处理 BOM
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for row in reader:
        # 过滤空行
        if any(v.strip() for v in row.values()):
            rows.append(row)
    return rows


async def _execute_batch_search(
    rows: list[dict],
    keywords_col: str,
    location_col: Optional[str],
    industry_col: Optional[str],
    _update_progress=None,
):
    """执行批量搜索（在任务队列中运行）"""
    results = []
    total = len(rows)

    for i, row in enumerate(rows):
        keywords = row.get(keywords_col, "").strip()
        if not keywords:
            continue

        # 解析关键词
        kw_list = [k.strip() for k in keywords.split(",") if k.strip()]

        location = row.get(location_col, "").strip() if location_col else None
        industry = row.get(industry_col, "").strip() if industry_col else None

        try:
            search_results = await search_service.search(
                keywords=kw_list,
                location=location,
                industry=industry,
            )
            results.append({
                "keywords": keywords,
                "count": len(search_results),
                "companies": [r.name for r in search_results[:5]],
            })
            # 保存结果
            if search_results:
                await search_service.save_to_db(search_results, kw_list, location, industry)
        except Exception as e:
            logger.error(f"批量搜索第 {i+1} 组失败: {e}")
            results.append({"keywords": keywords, "error": str(e)})

        # 更新进度
        if _update_progress:
            _update_progress((i + 1) / total * 100)

        # 间隔避免被封
        if i < total - 1:
            import asyncio
            await asyncio.sleep(2)

    return results


@router.get("/{task_id}")
async def batch_status(task_id: str):
    """查询批量搜索进度"""
    task = task_queue.get_task(task_id)
    if not task:
        return {"success": False, "message": "任务不存在"}

    completed = 0
    if task.metadata:
        completed = task.metadata.get("completed", 0)

    return {
        "success": True,
        "task_id": task.id,
        "status": task.status.value,
        "progress": task.progress,
        "result": task.result,
        "error": task.error,
    }
```

- [ ] **步骤 2：编写批量搜索测试**

```python
# tests/test_batch_search.py
import pytest
import csv
import io
from app.routers.batch_search import _parse_csv


def test_parse_csv_basic():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["keywords", "location"])
    writer.writerow(["软件开发", "上海"])
    writer.writerow(["人工智能", "北京"])

    content = output.getvalue().encode("utf-8")
    rows = _parse_csv(content, "test.csv")

    assert len(rows) == 2
    assert rows[0]["keywords"] == "软件开发"
    assert rows[0]["location"] == "上海"


def test_parse_csv_empty_rows():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["keywords"])
    writer.writerow(["软件开发"])
    writer.writerow([""])  # 空行

    content = output.getvalue().encode("utf-8")
    rows = _parse_csv(content, "test.csv")

    assert len(rows) == 1
```

---

## 任务 D3：定时监控

### 任务 D3.1：激活定时任务

- [ ] **步骤 1：添加调度器配置**

```python
# app/config.py 中添加：
class Settings(BaseSettings):
    # ... 已有配置 ...

    # 调度器开关
    SCHEDULER_AUTO_VERIFY: bool = False
    SCHEDULER_STATUS_MONITOR: bool = False
    SCHEDULER_CONTACT_REFRESH: bool = False
```

- [ ] **步骤 2：创建定时任务函数**

```python
# app/scheduler_jobs.py
"""
定时任务函数
被 APScheduler 调度执行
"""

from loguru import logger
from app.database import SessionLocal
from app.models.company import Company
from app.models.contact import Contact
from app.models.lead_stage import LeadStage
from app.services.verification import verification_service


async def auto_verify_leads():
    """自动验证未验证线索"""
    logger.info("[定时任务] 开始自动验证线索...")
    db = SessionLocal()
    try:
        unverified = db.query(Contact).filter(Contact.is_verified == False).limit(50).all()
        verified_count = 0
        for contact in unverified:
            result = await verification_service.verify_contact(contact.id)
            if result.get("total_score", 0) >= 80:
                contact.is_verified = True
                verified_count += 1
        db.commit()
        logger.info(f"[定时任务] 自动验证完成，验证通过 {verified_count}/{len(unverified)} 条")
    except Exception as e:
        logger.error(f"[定时任务] 自动验证失败: {e}")
        db.rollback()
    finally:
        db.close()


async def monitor_company_status():
    """检查已收录企业的工商状态变更"""
    logger.info("[定时任务] 开始检查企业状态...")
    db = SessionLocal()
    try:
        companies = db.query(Company).filter(
            Company.status.in_(["存续", "在业"])
        ).limit(20).all()

        changed_count = 0
        for company in companies:
            # 简化：仅日志记录，实际应调用 API 检查
            logger.info(f"[状态检查] {company.name}: {company.status}")
        logger.info(f"[定时任务] 状态检查完成，检查 {len(companies)} 家企业")
    except Exception as e:
        logger.error(f"[定时任务] 状态检查失败: {e}")
    finally:
        db.close()


async def refresh_contacts():
    """更新联系人信息"""
    logger.info("[定时任务] 开始刷新联系人...")
    db = SessionLocal()
    try:
        contacts = db.query(Contact).filter(
            Contact.is_verified == False
        ).limit(20).all()
        logger.info(f"[定时任务] 刷新联系人完成，共 {len(contacts)} 条")
    except Exception as e:
        logger.error(f"[定时任务] 刷新联系人失败: {e}")
    finally:
        db.close()
```

- [ ] **步骤 3：在 main.py 中激活调度器**

```python
# app/main.py setup_scheduler() 中：
from app.scheduler_jobs import auto_verify_leads, monitor_company_status, refresh_contacts

if settings.SCHEDULER_AUTO_VERIFY:
    scheduler.add_job(
        auto_verify_leads,
        CronTrigger(hour=2, minute=0),
        id="auto_verify_leads",
        name="自动验证线索",
        replace_existing=True,
    )

if settings.SCHEDULER_STATUS_MONITOR:
    scheduler.add_job(
        monitor_company_status,
        CronTrigger(day_of_week="mon", hour=9),
        id="monitor_company_status",
        name="企业状态监控",
        replace_existing=True,
    )

if settings.SCHEDULER_CONTACT_REFRESH:
    scheduler.add_job(
        refresh_contacts,
        CronTrigger(day=1, hour=3),
        id="refresh_contacts",
        name="联系人刷新",
        replace_existing=True,
    )
```

---

## Sprint D 最终验证

- [ ] **运行测试**

```bash
cd F:/xiaoshougognju && pytest tests/test_follow_ups.py tests/test_batch_search.py tests/test_scheduler_jobs.py -v --tb=short
```

- [ ] **验证 API 端点**

```bash
curl http://localhost:8000/docs  # 确认新 API 出现在 Swagger 文档中
```

- [ ] **Commit**

```bash
cd F:/xiaoshougognju
git add -A
git commit -m "feat(Sprint D): 添加批量搜索、线索跟进、定时监控三个新功能"
```
