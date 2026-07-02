import os

from sqlmodel import Session, SQLModel, create_engine


def make_engine(url: str):
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args)


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./canopy.db")
engine = make_engine(DATABASE_URL)


def init_db(target_engine=None):
    SQLModel.metadata.create_all(target_engine or engine)


def get_session():
    with Session(engine) as session:
        yield session
