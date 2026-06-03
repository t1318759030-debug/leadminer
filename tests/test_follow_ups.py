"""
线索跟进记录模型和 API 测试
"""
import pytest
from datetime import datetime
from app.database import SessionLocal
from app.models.company import Company
from app.models.follow_up import FollowUp, FOLLOW_UP_TYPE_LABELS


@pytest.fixture()
def setup_db():
    """每个测试前后清理（conftest 已处理建表）"""
    yield


class TestFollowUpModel:
    def test_create_follow_up(self):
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

    def test_list_follow_ups_by_company(self):
        db = SessionLocal()
        company = Company(name="多跟进公司")
        db.add(company)
        db.flush()

        for ft in ["call", "email", "note"]:
            db.add(FollowUp(company_id=company.id, follow_type=ft, content=f"测试{ft}"))
        db.commit()

        follow_ups = db.query(FollowUp).filter(
            FollowUp.company_id == company.id
        ).order_by(FollowUp.created_at.desc()).all()

        assert len(follow_ups) == 3
        db.close()

    def test_delete_follow_up(self):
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

    def test_follow_up_with_reminder(self):
        db = SessionLocal()
        company = Company(name="提醒测试公司")
        db.add(company)
        db.flush()

        reminder_dt = datetime(2026, 6, 1, 10, 0)
        fu = FollowUp(
            company_id=company.id,
            follow_type="meeting",
            content="面谈后需跟进",
            next_reminder=reminder_dt,
        )
        db.add(fu)
        db.commit()

        assert fu.next_reminder == reminder_dt
        db.close()


class TestFollowUpTypeLabels:
    def test_all_labels(self):
        assert FOLLOW_UP_TYPE_LABELS["call"] == "电话"
        assert FOLLOW_UP_TYPE_LABELS["email"] == "邮件"
        assert FOLLOW_UP_TYPE_LABELS["meeting"] == "面谈"
        assert FOLLOW_UP_TYPE_LABELS["note"] == "备注"

    def test_all_types_exist(self):
        from app.models.follow_up import FOLLOW_UP_TYPES
        types = dict(FOLLOW_UP_TYPES)
        assert len(types) == 4
        assert "call" in types
        assert "email" in types
        assert "meeting" in types
        assert "note" in types
