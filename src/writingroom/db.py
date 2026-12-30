import socket
import time
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from writingroom.config import settings


def _build_connect_args(database_url: str) -> dict:
    args: dict = {"prepare_threshold": None, "connect_timeout": 10}
    parsed = make_url(database_url)
    if parsed.host:
        for attempt in range(3):
            try:
                infos = socket.getaddrinfo(parsed.host, parsed.port or 5432, socket.AF_INET)
                if infos:
                    args["hostaddr"] = infos[0][4][0]
                    break
            except OSError:
                if attempt < 2:
                    time.sleep(0.3)
    return args


engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args=_build_connect_args(settings.database_url),
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
