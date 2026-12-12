import asyncio
import contextlib
import secrets
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .db import Problem, blob, browse, dump, node, now, require
from .media import preview
from .telegram import error_name, errors


class Login(BaseModel):
    api_id: int = 0
    api_hash: str = ""
    phone: str = ""
    code: str = ""
    password: str = ""


class Pair(BaseModel):
    files: int = 0
    metadata: int = 0
    confirm: bool = False
    initialize: bool = False


class Change(BaseModel):
    action: str
    ids: list[str] = []
    name: str = ""
    parent: str | None = None
    mode: Literal["keep", "skip", "replace", "error"] = "error"
    confirm: bool = False
    head: str = Field(min_length=32, max_length=32)


class Upload(BaseModel):
    path: list[str]
    size: int = Field(ge=0)
    parent: str | None = None
    mode: Literal["keep", "error"] = "keep"
    saved: int = 0


class Settings(BaseModel):
    parallel: int = Field(ge=1, le=4)
    interval: int = Field(ge=60, le=86400)
    cache: int = Field(ge=0, le=1048576)
    downloads: str


def pick_folder():
    from tkinter import Tk, filedialog

    root = Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        return filedialog.askdirectory(parent=root, mustexist=True)
    finally:
        root.destroy()


def create(rt, port, token):
    @contextlib.asynccontextmanager
    async def lifespan(app):
        rt.starting = True
        boot = asyncio.create_task(rt.boot())
        tick = asyncio.create_task(rt.periodic())
        yield
        for t in (tick, boot):
            t.cancel()
        await asyncio.gather(tick, boot, return_exceptions=True)
        await rt.detach()
        if rt.remote.client:
            await rt.remote.client.disconnect()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.launch_token = token
    host = f"127.0.0.1:{port}"
    cookie = secrets.token_urlsafe(36)
    cookie_name = f"td_{port}"

    @app.middleware("http")
    async def security(request: Request, call_next):
        h = request.headers
        if (
            h.get("host") != host
            or h.get("origin", "http://" + host) != "http://" + host
            or h.get("sec-fetch-site", "none") not in ("same-origin", "none")
        ):
            return Response(status_code=403)
        if request.url.path.startswith("/api/"):
            if request.method != "GET" and h.get("x-teledrive") != "1":
                return Response(status_code=403)
            if (
                request.url.path != "/api/v1/session"
                and request.cookies.get(cookie_name) != cookie
            ):
                return Response(status_code=401)
        try:
            res = await call_next(request)
        except errors.UnauthorizedError:
            await rt.detach()
            rt.remote.forget()
            res = JSONResponse({"error": "Session revoked"}, 401)
        except Exception as ex:  # noqa: BLE001 - never echo request data or RPC details
            res = JSONResponse(
                {"error": error_name(ex)}, 409 if isinstance(ex, Problem) else 502
            )
        res.headers["Cache-Control"] = "no-store"
        res.headers["Referrer-Policy"] = "no-referrer"
        res.headers["X-Content-Type-Options"] = "nosniff"
        res.headers["X-Frame-Options"] = "DENY"
        res.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self' blob:; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; worker-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        return res

    @app.exception_handler(RequestValidationError)
    async def invalid(req, exc):
        return JSONResponse({"error": "Invalid data"}, 422)

    pub = APIRouter(prefix="/api/v1")
    r = rt.remote

    @pub.post("/session")
    async def session(request: Request):
        body = await request.body()
        current = app.state.launch_token
        if not current or not secrets.compare_digest(body, current.encode()):
            return Response(status_code=403)
        app.state.launch_token = None
        res = JSONResponse(True)
        res.set_cookie(cookie_name, cookie, httponly=True, samesite="strict")
        return res

    @pub.get("/auth")
    async def status():
        return rt.status()

    @pub.post("/auth/{step}")
    async def auth(step: str, p: Login):
        async with rt.auth_lock:
            require(not rt.starting, "Busy")
            if step == "logout":
                require(
                    not rt.queue or not rt.queue.tasks and not rt.cat.busy,
                    "Transfers active",
                )
                await r.logout()
                await rt.detach()
            elif step == "resume":
                require(not rt.queue)
                await rt.boot()
                return rt.status()
            else:
                require(not r.user)
                try:
                    await r.login(step, p)
                    if r.storage:
                        await rt.attach()
                except Exception as ex:
                    if r.user:
                        rt.error = error_name(ex)
                        return rt.status()
                    raise
            rt.error = ""
            return rt.status()

    @pub.get("/storage")
    async def channels():
        require(r.user)
        return await r.list_channels()

    @pub.post("/storage")
    async def pair(p: Pair):
        async with rt.auth_lock:
            require(p.confirm and r.user and not rt.queue)
            await r.choose(p.files, p.metadata)
            await rt.attach(p.initialize or not p.metadata)
            return rt.status()

    async def ready():
        require(rt.queue, "Not connected")

    drive = APIRouter(prefix="/api/v1", dependencies=[Depends(ready)])

    @drive.get("/schema")
    async def schema():
        return app.openapi()

    @drive.get("/nodes")
    async def listing(
        section: str = "files",
        parent: str | None = None,
        q: str = "",
        kind: str = "",
        ext: str = "",
        low: int = 0,
        high: int = 2**63 - 1,
        since: int = 0,
        until: int = 2**63 - 1,
        sort: str = "name",
        desc: bool = False,
        offset: int = 0,
        limit: int = 150,
    ):
        require(0 < limit <= 500 and offset >= 0)
        return browse(
            rt.c,
            section,
            parent,
            q,
            kind,
            ext,
            low,
            high,
            since,
            until,
            sort,
            desc,
            offset,
            limit,
        )

    @drive.post("/nodes")
    async def change(p: Change):
        return await rt.change(p)

    @drive.get("/nodes/{id}")
    async def details(id: str):
        n = node(rt.c, id)
        return {"node": n, "data": blob(rt.c, n["blob"]) if n["blob"] else None}

    @drive.get("/saved")
    async def saved(before: int = 0):
        return await r.saved(before)

    @drive.post("/transfers")
    async def prepare(p: Upload):
        return rt.queue.prepare(**p.model_dump())

    @drive.put("/transfers/{id}")
    async def receive(id: str, request: Request):
        await rt.queue.receive(id, request.stream())

    @drive.post("/transfers/{id}/{action}")
    async def control(id: str, action: str):
        rt.queue.control(id, action)

    @drive.post("/content")
    async def download(ids: list[str]):
        return rt.queue.download(ids)

    @drive.get("/content/{id}")
    async def media(id: str, request: Request):
        n = node(rt.c, id)
        return preview(r, blob(rt.c, n["blob"]), n["ext"], request.headers.get("range"))

    @drive.get("/previews/{id}")
    async def thumb(id: str):
        n = node(rt.c, id)
        return Response(
            await rt.cache.thumb(
                r, blob(rt.c, n["blob"]), rt.settings["cache"] * 1024**2
            ),
            media_type="image/webp",
        )

    @drive.get("/events")
    async def events(request: Request):
        queue = rt.queue

        async def send():
            last = ""
            while queue is rt.queue and not await request.is_disconnected():
                value = dump(queue.public())
                if value != last:
                    yield "data: " + value + "\n\n"
                    last = value
                else:
                    yield ": ping\n\n"
                await asyncio.sleep(0.6 if queue.tasks else 1.5)

        return StreamingResponse(send(), media_type="text/event-stream")

    @drive.post("/sync/{action}")
    async def sync(action: str):
        if action == "backup":
            await rt.cat.backup()
        elif action == "cleanup":
            await rt.cleanup()
        elif action in ("check", "deep"):
            return await rt.check(action == "deep")
        elif action in ("pull", "restore"):
            await rt.cat.sync(full=action == "restore")
        else:
            raise Problem("Invalid action")
        if action in ("pull", "restore", "backup"):
            rt.last = now()
        rt.error = ""
        return rt.status()

    @drive.get("/export")
    async def export():
        async with rt.cat.lock:
            return JSONResponse(
                rt.cat.export(),
                headers={
                    "Content-Disposition": 'attachment; filename="TeleDrive.json"'
                },
            )

    @drive.post("/import")
    async def restore(body: dict):
        await rt.cat.restore_export(body["catalog"], body["head"])

    @drive.post("/settings")
    async def settings(p: Settings):
        rt.configure(p)

    @drive.post("/settings/cache")
    async def clear():
        rt.cache.trim(0)

    @drive.post("/settings/folder")
    async def folder():
        rt.picked = await asyncio.to_thread(pick_folder)
        return rt.picked

    @drive.get("/ads")
    async def ads():
        return await r.sponsored()

    @drive.post("/ads/{index}")
    async def ad(index: int, click: bool = False):
        await r.ad_event(index, click)

    app.include_router(pub)
    app.include_router(drive)
    app.mount(
        "/",
        StaticFiles(
            directory=Path(__file__).resolve().parents[2] / "frontend/dist",
            html=True,
            check_dir=False,
        ),
    )
    return app
