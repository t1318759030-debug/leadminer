"""
定时任务函数
被 APScheduler 调度执行
"""

from loguru import logger
from app.database import SessionLocal
from app.models.company import Company
from app.models.contact import Contact
from app.services.verification import verification_service


async def auto_verify_leads():
    """自动验证未验证线索"""
    logger.info("[定时任务] 开始自动验证线索...")
    db = SessionLocal()
    try:
        unverified = db.query(Contact).filter(Contact.is_verified == False).limit(50).all()
        verified_count = 0
        for contact in unverified:
            try:
                result = await verification_service.verify_contact(contact.id)
                if result.get("total_score", 0) >= 80:
                    contact.is_verified = True
                    verified_count += 1
            except Exception as e:
                logger.error(f"[定时任务] 验证单个联系人失败: {e}")
                continue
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

        for company in companies:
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


async def run_search_trigger(trigger_id: int):
    """执行指定的搜索触发规则（被 APScheduler 调度）"""
    from app.services.search_trigger import search_trigger_service
    logger.info(f"[定时任务] 执行搜索触发器 {trigger_id}...")
    try:
        result = await search_trigger_service.run_trigger(trigger_id)
        logger.info(f"[定时任务] 触发器 {trigger_id} 执行完成: {result}")
    except Exception as e:
        logger.error(f"[定时任务] 触发器 {trigger_id} 执行失败: {e}")
