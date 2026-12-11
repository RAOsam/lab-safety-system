"""get_db 依赖必须保证 session 用完就关。

历史问题：19 个接口全是 `Depends(lambda: SessionLocal())`，session 建出来
没人管，连接只进不出。这个文件把「必关」这件事钉住。
"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.database as database


@pytest.fixture()
def patched_factory(monkeypatch):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(database, "SessionLocal", factory)
    return factory


def _track_close(monkeypatch, session):
    calls = []
    monkeypatch.setattr(session, "close", lambda: calls.append(True))
    return calls


def test_get_db_yields_session_and_closes_it(patched_factory, monkeypatch):
    gen = database.get_db()
    db = next(gen)
    calls = _track_close(monkeypatch, db)

    with pytest.raises(StopIteration):
        next(gen)

    assert calls == [True], "请求结束时 session 必须被关闭"


def test_get_db_closes_even_when_handler_raises(patched_factory, monkeypatch):
    gen = database.get_db()
    db = next(gen)
    calls = _track_close(monkeypatch, db)

    with pytest.raises(RuntimeError, match="boom"):
        gen.throw(RuntimeError("boom"))

    assert calls == [True], "接口抛异常时也必须关闭连接"
