"""Persistence for the single-process local server."""

import os
import time
from contextlib import contextmanager
from pathlib import Path
from threading import RLock

from sqlalchemy import (
    JSON,
    Column,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.orm import DeclarativeBase, Session, relationship

ROOT = Path(__file__).resolve().parents[1]


def database_url():
    url = os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'chess.db'}")
    return url.replace("postgresql://", "postgresql+psycopg://", 1)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(32), nullable=False, unique=True)
    password = Column(String, nullable=False)


class Token(Base):
    __tablename__ = "sessions"
    digest = Column(String(64), primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False)
    expires = Column(Float, nullable=False)


class Profile(Base):
    __tablename__ = "chess_profiles"
    user_id = Column(ForeignKey("users.id"), primary_key=True)
    version = Column(Integer, nullable=False, default=1)
    data = Column(JSON, nullable=False)


class Game(Base):
    __tablename__ = "chess_games"
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    color = Column(String, nullable=False)
    initial = Column(String, nullable=False)
    base = Column(Integer, nullable=False)
    inc = Column(Integer, nullable=False)
    takebacks = Column(Integer, nullable=False)
    white = Column(Float, nullable=False)
    black = Column(Float, nullable=False)
    started = Column(Float, nullable=False, default=time.time)
    since = Column(Float, nullable=False)
    result = Column(String, nullable=False, default="*", index=True)
    reason = Column(String, nullable=False, default="")
    error = Column(String, nullable=False, default="")
    revision = Column(Integer, nullable=False, default=0)
    model = Column(String, nullable=False)
    profile_version = Column(Integer, nullable=False)
    snapshot = Column(JSON, nullable=False)
    review = Column(String, nullable=False, default="waiting")
    initial_cp = Column(Integer)
    moves = relationship("Ply", order_by="Ply.number", cascade="all,delete-orphan")


class Ply(Base):
    __tablename__ = "chess_moves"
    __table_args__ = (UniqueConstraint("game_id", "number"),)
    id = Column(Integer, primary_key=True)
    game_id = Column(ForeignKey("chess_games.id"), nullable=False)
    number = Column(Integer, nullable=False)
    uci = Column(String(5), nullable=False)
    san = Column(String, nullable=False)
    fen = Column(String, nullable=False)
    white = Column(Float, nullable=False)
    black = Column(Float, nullable=False)
    seconds = Column(Float, nullable=False)
    cp = Column(Integer)
    loss = Column(Integer)
    label = Column(String)
    insight = Column(JSON)


class Event(Base):
    __tablename__ = "chess_profile_events"
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    action = Column(String, nullable=False)
    game_id = Column(ForeignKey("chess_games.id"))
    at = Column(Float, default=time.time, nullable=False)
    details = Column(JSON, default=dict, nullable=False)


class Log(Base):
    __tablename__ = "chess_engine_logs"
    id = Column(Integer, primary_key=True)
    game_id = Column(ForeignKey("chess_games.id"), nullable=False, index=True)
    at = Column(Float, default=time.time, nullable=False)
    details = Column(JSON, nullable=False)


class Database:
    def __init__(self, url=None):
        self.engine = create_engine(url or database_url(), pool_pre_ping=True)
        if self.engine.dialect.name == "sqlite":

            @event.listens_for(self.engine, "connect")
            def configure(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")

        # No engine or password hashing work inside the critical section.
        self.lock = RLock()

    @contextmanager
    def session(self):
        with self.lock, Session(self.engine, expire_on_commit=False) as db, db.begin():
            yield db

    def migrate(self):
        from alembic import command
        from alembic.config import Config

        cfg = Config(str(ROOT / "alembic.ini"))
        with self.engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
