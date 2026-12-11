from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import MYSQL_URL

engine = create_engine(MYSQL_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI 依赖：一次请求一个 session，请求结束必定关闭。

    之前 19 个接口全是 `Depends(lambda: SessionLocal())`——session 建出来没人管，
    连接只进不出。演示时看不出问题，压测或长时间运行会把 MySQL 连接池吃干。
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
