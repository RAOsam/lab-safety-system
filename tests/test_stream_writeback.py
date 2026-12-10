"""流式答案回写断言。

历史 bug：流式接口建完记录就 return，answer 一直是空串，
qa_records 表里所有流式问答的答案都是空的。

这里用内存 SQLite 顶替 MySQL，只测回写这一段逻辑，不碰网络、不碰模型。
"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.routers.qa as qa
from app.database import Base
from app.models import QARecord


@pytest.fixture()
def db_factory(monkeypatch):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    # 把 qa 模块里的 SessionLocal 换成测试库
    monkeypatch.setattr(qa, "SessionLocal", factory)
    return factory


def _new_record(factory):
    db = factory()
    record = QARecord(user_id=None, question="如何正确使用灭火器？", answer="", risk_level="待分析")
    db.add(record)
    db.commit()
    record_id = record.id
    db.close()
    return record_id


def test_writeback_fills_answer_and_infers_risk(db_factory):
    record_id = _new_record(db_factory)

    qa._persist_stream_answer(
        record_id,
        "隐患类型：消防器材失效\n风险等级：高\n处置步骤：1. 立即更换",
        None,
    )

    db = db_factory()
    record = db.get(QARecord, record_id)
    assert record.answer.startswith("隐患类型：消防器材失效")
    assert record.risk_level == "高"
    db.close()


def test_writeback_uses_hint_for_knowledge_question(db_factory):
    record_id = _new_record(db_factory)

    qa._persist_stream_answer(record_id, "灭火器的使用分四步……", "无")

    db = db_factory()
    record = db.get(QARecord, record_id)
    assert record.risk_level == "无"
    db.close()


def test_empty_stream_is_marked_not_left_blank(db_factory):
    record_id = _new_record(db_factory)

    qa._persist_stream_answer(record_id, "")

    db = db_factory()
    record = db.get(QARecord, record_id)
    assert record.answer == "(流式输出为空)"
    assert record.risk_level == "待分析"
    db.close()


def test_unknown_record_does_not_raise(db_factory):
    # 回写失败不该把已经吐给用户的内容变成 500
    qa._persist_stream_answer(9999, "任意内容")
