from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from .config import setting


@lru_cache
def engine():
    return create_engine(
        setting("DATABASE_URL"),
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"options": "-c timezone=UTC", "connect_timeout": 5},
    )


def database():
    with Session(engine()) as session:
        yield session
