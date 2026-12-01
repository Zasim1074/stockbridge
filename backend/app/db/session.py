from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.base import Base

database_url = settings.database_url
connection_args = {"prepare_threshold": None} if ":6543/" in database_url else {}
engine = create_engine(
    database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=0,
    pool_timeout=30,
    pool_recycle=1800,
    connect_args=connection_args,
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

def get_db():
    with SessionLocal() as session:
        yield session

