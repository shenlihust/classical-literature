"""独立 FastAPI 服务：只读内容、账户与收藏接口，前端由 Next.js 提供。"""
from __future__ import annotations

from contextlib import contextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .accounts import account_router
from .db import check_schema, connect, database_path
from .journey import journey
from .repository import Catalog


def create_app(path=None, *, preview=False, auth_config=None):
    target = database_path(path)
    with connect(target, readonly=True) as db:
        check_schema(db)
    app = FastAPI(title="古诗文内容 API", version="0.1.0")
    app.include_router(account_router(target, preview=preview, config=auth_config))
    if preview:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]"])

    @contextmanager
    def catalog():
        with connect(target, readonly=True) as db:
            yield Catalog(db, preview=preview)

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith(("/api/auth/", "/api/favorites/", "/api/admin/")):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        if preview:
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response

    @app.get("/health")
    @app.get("/api/meta")
    def health():
        with catalog() as c:
            return {"status": "ok", "mode": "preview" if preview else "published",
                    "works": c.works(page_size=1)["total"]}

    @app.get("/api/home")
    def home():
        with catalog() as c:
            results = c.works(page_size=6)
            featured = c.work("W08") or (c.work(results["items"][0]["id"]) if results["items"] else None)
            return {"works": results["items"], "total": results["total"],
                    "featured": featured, "authors": c.authors()}

    @app.get("/api/filters")
    def filters(kind: str = Query("", pattern="^(|poetry|poem|ci|prose)$")):
        with catalog() as c:
            return c.filters(kind=kind)

    @app.get("/api/works")
    def works_api(q: str = Query("", max_length=200), kind: str = Query("", pattern="^(|poetry|poem|ci|prose)$"),
                  form: str = Query("", max_length=40), author: str = Query("", max_length=40),
                  dynasty: str = Query("", max_length=30), textbook: str = Query("", max_length=100),
                  page: int = Query(1, ge=1, le=10000),
                  page_size: int = Query(8, ge=1, le=30)):
        with catalog() as c:
            return c.works(q=q.strip(), kind=kind, form=form, author=author, dynasty=dynasty, textbook=textbook,
                           page=page, page_size=page_size)

    @app.get("/api/works/{wid}")
    def work_api(wid: str):
        with catalog() as c:
            work = c.work(wid)
            if work is None:
                raise HTTPException(404, "作品不存在或尚未发布")
            return work

    @app.get("/api/authors")
    def authors_api(q: str = Query("", max_length=80), dynasty: str = Query("", max_length=30)):
        with catalog() as c:
            return {"items": c.authors(q.strip(), dynasty=dynasty)}

    @app.get("/api/authors/{pid}")
    @app.get("/api/people/{pid}")
    def person_api(request: Request, pid: str):
        with catalog() as c:
            person = c.person(pid, author_only=request.url.path.startswith("/api/authors/"))
            if person is None:
                raise HTTPException(404, "人物不存在或尚未发布")
            return person

    @app.get("/api/authors/{pid}/journey")
    def journey_api(pid: str):
        with catalog() as c:
            person = c.person(pid, author_only=True)
            if person is None:
                raise HTTPException(404, "作者不存在或尚未发布")
            return journey(c, person)

    @app.get("/api/timeline")
    def timeline_api(authors: str = Query("P03,P01,P02", max_length=100),
                     year: int = Query(1057, ge=-1000, le=3000),
                     mode: str = Query("year", pattern="^(year|age)$"), age: int = Query(20, ge=0, le=120)):
        ids = list(dict.fromkeys(x for x in authors.split(",") if x))[:5]
        with catalog() as c:
            return c.comparison(ids, year=year, mode=mode, age=age)
    return app
