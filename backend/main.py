import asyncio
import hashlib
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import defer
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend import game
from backend.db import ROOT, Database, Game, Ply, Profile, Token, User
from backend.worker import Worker
from engine.profile import MODEL, empty

COOKIE = "chess_session"
TTL = 7 * 86400
hasher = PasswordHasher()


class Credentials(BaseModel):
    name: str = Field(pattern="^[a-zA-Z0-9_-]{3,32}$")
    password: str = Field(min_length=8, max_length=128)


class Settings(BaseModel):
    color: Literal["white", "black", "random"] = "white"
    base: int = Field(600, ge=0, le=86400)
    inc: int = Field(0, ge=0, le=600)
    fen: str = Field("", max_length=160)
    takebacks: bool = False


class Command(BaseModel):
    revision: int = Field(ge=0)
    action: Literal["move", "resign", "takeback", "offer", "claim", "retry", "tips"]
    uci: str = Field("", max_length=5)


class Limit:
    def __init__(self):
        self.hits = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, key, count):
        with self.lock:
            now = time.monotonic()
            q = self.hits[key]
            while q and now - q[0] >= 60:
                q.popleft()
            if len(q) >= count:
                game.reject("Too many requests. Wait a minute.", 429)
            q.append(now)


def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def local(request):
    origin = request.headers.get("origin")
    return not origin or origin in (
        "http://" + request.headers["host"],
        "https://" + request.headers["host"],
    )


def create_app(database=None, background=True):
    database = database or Database()
    limit = Limit()

    @asynccontextmanager
    async def lifespan(app):
        database.migrate()
        if background:
            worker = Worker(database)
            worker.thread.start()
        try:
            yield
        finally:
            if background:
                worker.close()
            database.engine.dispose()

    app = FastAPI(title="REAL AI Chess", lifespan=lifespan)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )

    @app.middleware("http")
    async def protect(request, call_next):
        if request.method != "GET" and not local(request):
            return Response(status_code=403)
        result = await call_next(request)
        if request.url.path.startswith("/api"):
            result.headers["Cache-Control"] = "no-store"
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["X-Frame-Options"] = "DENY"
        return result

    def session_owner(db, raw):
        token = db.get(Token, digest(raw or ""))
        return token.user_id if token and token.expires > time.time() else None

    def auth(db, raw):
        uid = session_owner(db, raw)
        if uid is None:
            game.reject("Sign in to continue.", 401)
        return uid

    def current(request: Request):
        with database.session() as db:
            return auth(db, request.cookies.get(COOKIE))

    def identity(user):
        # The tilde is deliberately outside the registered username alphabet.
        guest = user.name.startswith("~")
        return {"name": "Guest" if guest else user.name, "guest": guest}

    def issue(db, user, response):
        now = time.time()
        db.execute(delete(Token).where(Token.expires <= now))
        raw = secrets.token_urlsafe(32)
        db.add(Token(digest=digest(raw), user_id=user.id, expires=now + TTL))
        response.set_cookie(
            COOKIE,
            raw,
            max_age=TTL,
            httponly=True,
            samesite="strict",
            secure=os.getenv("SECURE_COOKIE") == "1",
        )
        game.event(db, user.id, "login")
        return identity(user)

    @app.post("/api/guest", status_code=201)
    def guest(request: Request, response: Response):
        limit.check(("auth", request.client.host), 20)
        with database.session() as db:
            if session_owner(db, request.cookies.get(COOKIE)):
                game.reject("Already signed in. Refresh this page.")
            # A guest can only authenticate through the issued session.
            user = User(name="~" + secrets.token_hex(14), password="!")
            db.add(user)
            db.flush()
            db.add(Profile(user_id=user.id, data=empty()))
            return issue(db, user, response)

    @app.post("/api/save-guest")
    def save_guest(
        data: Credentials, request: Request, response: Response, uid=Depends(current)
    ):
        limit.check(("auth", request.client.host), 20)
        hashed = hasher.hash(data.password)
        with database.session() as db:
            user = db.get(User, uid)
            if (
                auth(db, request.cookies.get(COOKIE)) != uid
                or not identity(user)["guest"]
            ):
                game.reject("A guest session is required.")
            if db.scalar(select(User).filter_by(name=data.name.lower())):
                game.reject("That username is taken.")
            user.name = data.name.lower()
            user.password = hashed
            db.execute(delete(Token).filter_by(user_id=uid))
            game.event(db, uid, "save_guest")
            return issue(db, user, response)

    @app.post("/api/register", status_code=201)
    def register(data: Credentials, request: Request, response: Response):
        limit.check(("auth", request.client.host), 20)
        hashed = hasher.hash(data.password)
        with database.session() as db:
            if db.scalar(select(User).filter_by(name=data.name.lower())):
                game.reject("That username is taken.")
            user = User(name=data.name.lower(), password=hashed)
            db.add(user)
            db.flush()
            db.add(Profile(user_id=user.id, data=empty()))
            return issue(db, user, response)

    @app.post("/api/login")
    def login(data: Credentials, request: Request, response: Response):
        limit.check(("auth", request.client.host), 20)
        with database.session() as db:
            user = db.scalar(select(User).filter_by(name=data.name.lower()))
        try:
            if not user or not hasher.verify(user.password, data.password):
                game.reject("Invalid username or password.", 401)
        except VerificationError:
            game.reject("Invalid username or password.", 401)
        with database.session() as db:
            return issue(db, user, response)

    @app.post("/api/logout")
    def logout(request: Request, response: Response):
        with database.session() as db:
            db.execute(
                delete(Token).filter_by(digest=digest(request.cookies.get(COOKIE, "")))
            )
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @app.get("/api/me")
    def me(uid=Depends(current)):
        with database.session() as db:
            return {
                **identity(db.get(User, uid)),
                "limit": int(os.getenv("ACTIVE_LIMIT", "1")),
            }

    @app.get("/api/profile")
    def profile(uid=Depends(current)):
        with database.session() as db:
            p = db.get(Profile, uid)
            return dict(**p.data, version=p.version, model=MODEL)

    @app.post("/api/profile/reset")
    def reset(uid=Depends(current)):
        limit.check(("reset", uid), 5)
        with database.session() as db:
            if db.scalar(select(Game.id).filter_by(user_id=uid, result="*")):
                game.reject("Finish your active games before resetting.")
            p = db.get(Profile, uid)
            p.data = empty()
            p.version += 1
            game.event(db, uid, "reset", version=p.version)
            return {"version": p.version}

    @app.get("/api/games")
    def games(practice: bool = False, uid=Depends(current)):
        with database.session() as db:
            summaries = [
                game.summary(g)
                for g in db.scalars(
                    select(Game)
                    .options(defer(Game.snapshot))
                    .filter_by(user_id=uid)
                    .order_by(Game.id.desc())
                )
            ]
            if practice:
                # Avoid loading full move histories on the Games page. The side
                # to move in the resulting FEN is the opposite of the mover.
                counts = defaultdict(int)
                rows = (
                    select(Ply.game_id, Ply.fen, Game.color)
                    .join(Game)
                    .where(
                        Game.user_id == uid,
                        Game.review == "complete",
                        Game.result != "*",
                        Ply.loss >= 35,
                        Ply.insight["pv"][0].as_string() != Ply.uci,
                    )
                )
                for gid, fen, color in db.execute(rows):
                    if game.side(" b " in fen) == color:
                        counts[gid] += 1
                for summary in summaries:
                    summary["practice"] = counts[summary["id"]]
            return summaries

    @app.post("/api/games", status_code=201)
    def create(config: Settings, uid=Depends(current)):
        limit.check(("start", uid), 15)
        with database.session() as db:
            return game.state(game.create(db, uid, config), time.time())

    @app.get("/api/games/{gid}")
    def read(gid: int, uid=Depends(current)):
        with database.session() as db:
            g = game.owned(db, uid, gid)
            game.flag(db, g, time.time())
            return game.state(g, time.time())

    @app.get("/api/games/{gid}/practice/{number}")
    def practice(gid: int, number: int, uid=Depends(current)):
        with database.session() as db:
            return game.practice(game.owned(db, uid, gid), number)

    @app.get("/api/games/{gid}/pgn")
    def pgn(gid: int, annotated: bool = False, uid=Depends(current)):
        with database.session() as db:
            g = game.owned(db, uid, gid)
            game.flag(db, g, time.time())
            return Response(
                game.export(g, identity(db.get(User, uid))["name"], annotated),
                media_type="application/x-chess-pgn",
                headers={
                    "Content-Disposition": f'attachment; filename="real-ai-{gid}{"-review" if annotated else ""}.pgn"'
                },
            )

    @app.post("/api/games/{gid}")
    def command(gid: int, cmd: Command, uid=Depends(current)):
        limit.check(("play", uid), 180)
        with database.session() as db:
            g = game.owned(db, uid, gid)
            game.action(db, g, cmd, time.time())
            return game.state(g, time.time())

    def update(raw, gid, revision):
        with database.session() as db:
            uid = auth(db, raw)
            g = game.owned(db, uid, gid)
            now = time.time()
            game.flag(db, g, now)
            if revision != g.revision:
                return uid, game.state(g, now)
            return uid, dict(id=gid, revision=revision, **game.clocks(g, now))

    @app.websocket("/api/live/{gid}")
    async def stream(ws: WebSocket, gid: int):
        if not local(ws):
            return await ws.close(code=1008)
        raw = ws.cookies.get(COOKIE)
        try:
            uid, snapshot = await run_in_threadpool(update, raw, gid, None)
            limit.check(("connect", uid), 60)
            await ws.accept()
            while True:
                await ws.send_json(snapshot)
                try:
                    payload = await asyncio.wait_for(ws.receive_json(), 0.3)
                except TimeoutError:
                    _, snapshot = await run_in_threadpool(
                        update, raw, gid, snapshot["revision"]
                    )
                    continue
                try:
                    _, _ = await run_in_threadpool(
                        update, raw, gid, snapshot["revision"]
                    )
                    snapshot = await run_in_threadpool(
                        command, gid, Command.model_validate(payload), uid
                    )
                except (HTTPException, ValidationError) as exc:
                    await ws.send_json(
                        {"message": getattr(exc, "detail", "Invalid action.")}
                    )
                    _, snapshot = await run_in_threadpool(update, raw, gid, None)
        except (HTTPException, ValueError):
            await ws.close(code=1008)
        except WebSocketDisconnect:
            pass

    dist = ROOT / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True))
    return app


app = create_app()
