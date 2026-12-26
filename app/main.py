from __future__ import annotations

import asyncio
import logging
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import text

from app.api import admin, live, public
from app.api.deps import client_ip
from app.core.config import get_settings
from app.core.hosts import host_ok
from app.core.ratelimit import SlidingWindowLimiter
from app.db.session import session_scope
from app.services.errors import NotFoundError, UnavailableError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("app")
settings = get_settings()
BASE = Path(__file__).parent / "web"

app = FastAPI(title="Cricket Intelligence AI", version="0.2.0",
              description="AI-powered cricket predictions, live analytics and tournament intelligence.")
templates = Jinja2Templates(directory=str(BASE / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")

limiter = SlidingWindowLimiter(settings.rate_limit_per_minute)
heavy = SlidingWindowLimiter(settings.heavy_rate_limit_per_minute)


@app.middleware("http")
async def guard(request: Request, call_next):
    rid = uuid.uuid4().hex[:12]
    path = request.url.path
    ip = client_ip(request)
    if path != "/health" and not host_ok(request.headers.get("host"), settings.hosts):  # /health exempt for platform probes
        return JSONResponse({"error": "invalid_host"}, status_code=400)
    if path != "/health" and not path.startswith("/static"):
        heavy_path = request.method == "POST" and path.startswith("/api/") and not path.startswith("/api/admin")
        if not limiter.allow(ip) or (heavy_path and not heavy.allow(ip)):
            return JSONResponse({"error": "rate_limited", "message": "Too many requests. Please slow down."},
                                status_code=429, headers={"Retry-After": "30"})
    try:
        if path.startswith("/api/live/stream"):
            resp = await call_next(request)
        else:
            resp = await asyncio.wait_for(call_next(request), timeout=settings.request_timeout_seconds)
    except asyncio.TimeoutError:
        log.error("timeout rid=%s path=%s", rid, path)
        return JSONResponse({"error": "timeout", "request_id": rid}, status_code=504)
    resp.headers["X-Request-ID"] = rid
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' "
        "https://cdn.jsdelivr.net; img-src 'self' data:; font-src 'self' https://cdn.jsdelivr.net; connect-src 'self'")
    if settings.is_prod:
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if path.startswith("/api/") and "cache-control" not in resp.headers:
        resp.headers["Cache-Control"] = "no-store" if path.startswith("/api/admin") else "public, max-age=15"
    return resp


if settings.cors:
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors, allow_methods=["GET", "POST"],
                       allow_headers=["Authorization", "Content-Type"], allow_credentials=False)


@app.exception_handler(NotFoundError)
async def _nf(_, e):
    return JSONResponse({"error": "not_found", "message": str(e)}, status_code=404)


@app.exception_handler(UnavailableError)
async def _un(_, e):
    return JSONResponse({"error": "unavailable", "message": str(e)}, status_code=503)


@app.exception_handler(ValueError)
async def _ve(_, e):
    return JSONResponse({"error": "bad_request", "message": str(e)}, status_code=400)


@app.exception_handler(Exception)
async def _any(request: Request, e: Exception):
    rid = uuid.uuid4().hex[:12]
    log.exception("unhandled error rid=%s path=%s", rid, request.url.path)  # details only in server logs
    return JSONResponse({"error": "internal_error", "request_id": rid}, status_code=500)


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}


@app.get("/health/ready", include_in_schema=False)
def ready():
    try:
        with session_scope() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ready"}
    except Exception:
        return JSONResponse({"status": "database_unavailable"}, status_code=503)


app.include_router(public.router)
app.include_router(live.router)
app.include_router(admin.router)

PAGES = {"": "overview", "predictor": "predictor", "live": "live", "teams": "teams", "players": "players",
         "simulator": "simulator", "standings": "standings", "history": "history", "analytics": "analytics",
         "about": "about", "admin": "admin"}


def _page(name: str):
    async def view(request: Request):
        tpl = f"{name}.html" if (BASE / "templates" / f"{name}.html").exists() else "placeholder.html"
        return templates.TemplateResponse(request, tpl, {"page": name})
    return view


for path, name in PAGES.items():
    app.add_api_route("/" + path, _page(name), methods=["GET"], include_in_schema=False)
