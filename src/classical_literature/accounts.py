"""本站账户、GitHub 授权和收藏；第三方令牌不持久化。"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
import uuid
from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import inspect

from .db import SCHEMA_FILE, connect
from .repository import Catalog

SESSION_COOKIE = "classical_session"
STATE_COOKIE = "classical_oauth"
SESSION_SECONDS = 60 * 60 * 24 * 14
ACCOUNT_TABLES = {
    "app_user", "user_identity", "user_session", "oauth_attempt",
    "favorite_work", "favorite_author", "account_audit",
}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def safe_return(value):
    # Only same-site absolute paths; encoded delimiters cannot become a host.
    if (not value.startswith("/") or value.startswith("//")
            or any(c in value for c in ("\\", "%", "\r", "\n"))):
        return "/favorites"
    return value


@dataclass(frozen=True)
class AuthConfig:
    origin: str
    client_id: str
    client_secret: str

    @classmethod
    def from_env(cls):
        origin = os.environ.get("SITE_ORIGIN", "http://127.0.0.1:3221").rstrip("/")
        parsed = urlsplit(origin)
        if (parsed.scheme not in {"https", "http"} or not parsed.netloc
                or parsed.path or parsed.query or parsed.fragment or parsed.username is not None
                or (parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"})):
            raise ValueError("SITE_ORIGIN 必须为 HTTPS 源地址；仅本机允许 HTTP")
        return cls(origin, os.environ.get("GITHUB_CLIENT_ID", ""),
                   os.environ.get("GITHUB_CLIENT_SECRET", ""))

    @property
    def enabled(self):
        return bool(self.client_id and self.client_secret)

    @property
    def callback(self):
        return self.origin + "/api/auth/github/callback"


def apply_account_schema(path, expected_database, expected_schema):
    """已有库显式增表：核对目标，使用与空库基线完全一致的 SQL。"""
    with connect(path) as db:
        target = dict(db.execute(
            "SELECT current_database() AS database,current_schema() AS schema").fetchone())
        if target != {"database": expected_database, "schema": expected_schema}:
            raise ValueError("数据库或 schema 与指定目标不一致，未执行变更")
        db.execute("SELECT pg_advisory_xact_lock(83427003)")
        existing = set(inspect(db.connection).get_table_names(schema=expected_schema))
        if ACCOUNT_TABLES <= existing:
            return {**target, "changed": False, "tables": sorted(ACCOUNT_TABLES)}
        if ACCOUNT_TABLES & existing:
            raise ValueError("账户表部分存在，请先核查结构，拒绝覆盖")
        sql = SCHEMA_FILE.read_text().split("-- BEGIN ACCOUNT SCHEMA\n", 1)[1]
        db.connection.exec_driver_sql(sql.split("-- END ACCOUNT SCHEMA", 1)[0])
        db.commit()
        actual = set(inspect(db.connection).get_table_names(schema=expected_schema))
        if not ACCOUNT_TABLES <= actual:
            raise ValueError("账户表回读失败")
        return {**target, "changed": True, "tables": sorted(ACCOUNT_TABLES)}


def set_role(path, github_id, role):
    if role not in {"user", "admin"}:
        raise ValueError("角色无效")
    with connect(path) as db:
        db.execute("SELECT pg_advisory_xact_lock(83427004)")
        user = db.execute("""SELECT u.id,u.role FROM app_user u JOIN user_identity i
            ON i.user_id=u.id WHERE i.provider='github' AND i.subject=? FOR UPDATE OF u""",
                          (str(github_id),)).fetchone()
        if not user:
            raise ValueError("该 GitHub 用户尚未登录本站；请先登录，再按稳定的 GitHub 数字 ID 授权")
        if user["role"] == "admin" and role != "admin":
            count = db.execute("SELECT count(*) FROM app_user WHERE role='admin'").fetchone()[0]
            if count <= 1:
                raise ValueError("不能移除最后一位管理员")
        db.execute("UPDATE app_user SET role=? WHERE id=?", (role, user["id"]))
        db.execute("INSERT INTO account_audit(user_id,action) VALUES (?,?)",
                   (user["id"], f"local-cli:set-role:{role}"))
        db.commit()
        return dict(db.execute("SELECT id,display_name,role FROM app_user WHERE id=?",
                               (user["id"],)).fetchone())


async def github_profile(config, code, verifier):
    async with httpx.AsyncClient(timeout=15) as client:
        token = await client.post("https://github.com/login/oauth/access_token", data={
            "client_id": config.client_id, "client_secret": config.client_secret,
            "code": code, "redirect_uri": config.callback, "code_verifier": verifier,
        }, headers={"Accept": "application/json"})
        token.raise_for_status()
        body = token.json()
        access = body.get("access_token") if isinstance(body, dict) else None
        if not isinstance(access, str) or not access:
            raise ValueError("GitHub 未返回令牌")
        result = await client.get("https://api.github.com/user", headers={
            "Authorization": f"Bearer {access}", "Accept": "application/vnd.github+json",
        })
        result.raise_for_status()
        profile = result.json()
        if (not isinstance(profile, dict) or type(profile.get("id")) is not int or profile["id"] <= 0
                or not isinstance(profile.get("login"), str) or not profile["login"]):
            raise ValueError("GitHub 身份无效")
        return profile


def account_router(path, *, preview=False, config=None):
    config = config or AuthConfig.from_env()
    router = APIRouter(prefix="/api")

    def current_user(request, *, required=True, admin=False):
        token = request.cookies.get(SESSION_COOKIE, "")
        with connect(path, readonly=True) as db:
            row = db.execute("""SELECT u.id,u.display_name,u.role,i.login AS github_login,
                i.subject AS github_id FROM user_session s JOIN app_user u ON u.id=s.user_id
                JOIN user_identity i ON i.user_id=u.id AND i.provider='github'
                WHERE s.token_hash=? AND s.expires_at>CURRENT_TIMESTAMP""", (digest(token),)).fetchone()
        if not row:
            if required:
                raise HTTPException(401, "请先登录")
            return None
        if admin and row["role"] != "admin":
            raise HTTPException(403, "需要管理员权限")
        return dict(row)

    def check_write(request):
        if (request.headers.get("origin") != config.origin
                or request.headers.get("x-classical-request") != "1"):
            raise HTTPException(403, "请求来源校验失败，请刷新页面重试")

    def cookie(response, name, value, age):
        response.set_cookie(name, value, max_age=age, httponly=True,
                            secure=config.origin.startswith("https:"), samesite="lax", path="/")

    def fail(reason):
        response = RedirectResponse(config.origin + "/login?error=" + reason, status_code=303)
        response.delete_cookie(STATE_COOKIE, path="/")
        return response

    @router.get("/auth/me")
    def me(request: Request):
        return {"user": current_user(request, required=False), "github_enabled": config.enabled}

    @router.get("/auth/github/start")
    def start(request: Request, return_to: str = Query("/favorites", max_length=1500)):
        if not config.enabled:
            return fail("unavailable")
        state, browser, verifier = (secrets.token_urlsafe(32) for _ in range(3))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        with connect(path) as db:
            db.execute("DELETE FROM oauth_attempt WHERE expires_at<CURRENT_TIMESTAMP")
            # One active attempt per browser; repeat clicks invalidate the old attempt.
            db.execute("DELETE FROM oauth_attempt WHERE browser_hash=?",
                       (digest(request.cookies.get(STATE_COOKIE, "")),))
            db.execute("""INSERT INTO oauth_attempt VALUES (?,?,?,?,CURRENT_TIMESTAMP+INTERVAL '10 minutes')""",
                       (digest(state), digest(browser), verifier, safe_return(return_to)))
            db.commit()
        response = RedirectResponse("https://github.com/login/oauth/authorize?" + urlencode({
            "client_id": config.client_id, "redirect_uri": config.callback,
            "scope": "", "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        }), status_code=303)
        cookie(response, STATE_COOKIE, browser, 600)
        return response

    @router.get("/auth/github/callback")
    async def callback(request: Request, state: str = Query("", max_length=200),
                       code: str = Query("", max_length=1000), error: str = Query("", max_length=200)):
        if not config.enabled:
            return fail("unavailable")
        with connect(path) as db:
            attempt = db.execute("""DELETE FROM oauth_attempt WHERE state_hash=?
                AND browser_hash=? AND expires_at>CURRENT_TIMESTAMP RETURNING verifier,return_to""",
                (digest(state), digest(request.cookies.get(STATE_COOKIE, "")))).fetchone()
            db.commit()
        if not attempt:
            return fail("expired")
        if error or not code:
            return fail("cancelled")
        try:
            profile = await github_profile(config, code, attempt["verifier"])
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            return fail("github")
        token = secrets.token_urlsafe(32)
        subject = str(profile["id"])
        with connect(path) as db:
            # Stable provider ID, never nickname/email; concurrent first logins share one account.
            db.execute("SELECT pg_advisory_xact_lock(hashtextextended(?,0))", ("github:" + subject,))
            identity = db.execute("SELECT user_id FROM user_identity WHERE provider='github' AND subject=?",
                                  (subject,)).fetchone()
            uid = identity[0] if identity else str(uuid.uuid4())
            name = str(profile.get("name") or profile["login"])[:100]
            if not identity:
                db.execute("INSERT INTO app_user(id,display_name) VALUES (?,?)", (uid, name))
                db.execute("INSERT INTO user_identity VALUES ('github',?,?,?)",
                           (subject, uid, profile["login"]))
            else:
                db.execute("UPDATE app_user SET display_name=? WHERE id=?", (name, uid))
                db.execute("UPDATE user_identity SET login=? WHERE provider='github' AND subject=?",
                           (profile["login"], subject))
            db.execute("DELETE FROM user_session WHERE token_hash=? OR expires_at<CURRENT_TIMESTAMP",
                       (digest(request.cookies.get(SESSION_COOKIE, "")),))
            db.execute("INSERT INTO user_session VALUES (?,?,CURRENT_TIMESTAMP+INTERVAL '14 days')",
                       (digest(token), uid))
            db.commit()
        response = RedirectResponse(config.origin + attempt["return_to"], status_code=303)
        cookie(response, SESSION_COOKIE, token, SESSION_SECONDS)
        response.delete_cookie(STATE_COOKIE, path="/")
        return response

    @router.post("/auth/logout")
    def logout(request: Request):
        check_write(request)
        with connect(path) as db:
            db.execute("DELETE FROM user_session WHERE token_hash=?",
                       (digest(request.cookies.get(SESSION_COOKIE, "")),))
            db.commit()
        response = JSONResponse({"ok": True})
        response.delete_cookie(SESSION_COOKIE, path="/")
        return response

    def favorite_spec(kind):
        if kind == "works":
            return "favorite_work", "work_id"
        if kind == "authors":
            return "favorite_author", "person_id"
        raise HTTPException(404, "收藏类型不存在")

    def visible(db, kind, item_id):
        catalog = Catalog(db, preview=preview)
        if kind == "works":
            return db.execute(f"""SELECT w.id FROM work w JOIN work_version v
                ON v.id=w.preferred_version_id WHERE w.id=? AND {catalog.work_condition()}""",
                              (item_id,)).fetchone()
        return db.execute(f"""SELECT p.id FROM person p JOIN author_profile a ON a.person_id=p.id
            WHERE p.id=? AND {catalog.visible('p')} AND {catalog.visible('a')}""", (item_id,)).fetchone()

    @router.get("/favorites/{kind}")
    def favorites(request: Request, kind: str, page: int = Query(1, ge=1),
                  page_size: int = Query(20, ge=1, le=50)):
        user = current_user(request)
        table, key = favorite_spec(kind)
        with connect(path, readonly=True) as db:
            catalog = Catalog(db, preview=preview)
            if kind == "works":
                joins = "JOIN work w ON w.id=f.work_id JOIN work_version v ON v.id=w.preferred_version_id"
                fields, condition = "w.id,w.display_title AS title,w.kind AS subtitle", catalog.work_condition()
            else:
                joins = "JOIN person p ON p.id=f.person_id JOIN author_profile a ON a.person_id=p.id"
                fields = "p.id,p.display_name AS title,p.dynasty AS subtitle"
                condition = f"{catalog.visible('p')} AND {catalog.visible('a')}"
            where = f"FROM {table} f {joins} WHERE f.user_id=? AND {condition}"
            total = db.execute(f"SELECT count(*) {where}", (user["id"],)).fetchone()[0]
            rows = db.execute(f"""SELECT {fields},f.created_at {where}
                ORDER BY f.created_at DESC,f.{key} LIMIT ? OFFSET ?""",
                (user["id"], page_size, (page - 1) * page_size))
            return {"items": [dict(row) for row in rows], "total": total, "page": page}

    @router.get("/favorites/{kind}/{item_id}")
    def favorite_status(request: Request, kind: str, item_id: str):
        user = current_user(request)
        table, key = favorite_spec(kind)
        with connect(path, readonly=True) as db:
            if not visible(db, kind, item_id):
                raise HTTPException(404, "内容不存在或当前不可见")
            row = db.execute(f"SELECT 1 FROM {table} WHERE user_id=? AND {key}=?", (user["id"], item_id)).fetchone()
            return {"saved": bool(row)}

    @router.put("/favorites/{kind}/{item_id}")
    @router.delete("/favorites/{kind}/{item_id}")
    def save_favorite(request: Request, kind: str, item_id: str):
        check_write(request)
        user = current_user(request)
        table, key = favorite_spec(kind)
        saved = request.method == "PUT"
        with connect(path) as db:
            if saved:
                if not visible(db, kind, item_id):
                    raise HTTPException(404, "内容不存在或当前不可见")
                db.execute(f"INSERT INTO {table}(user_id,{key}) VALUES (?,?) ON CONFLICT DO NOTHING",
                           (user["id"], item_id))
            else:
                db.execute(f"DELETE FROM {table} WHERE user_id=? AND {key}=?", (user["id"], item_id))
            db.commit()
        return {"saved": saved}

    @router.get("/admin/users")
    def admin_users(request: Request, page: int = Query(1, ge=1)):
        current_user(request, admin=True)
        with connect(path, readonly=True) as db:
            total = db.execute("SELECT count(*) FROM app_user").fetchone()[0]
            rows = db.execute("""SELECT u.id,u.display_name,u.role,u.created_at,
                i.login AS github_login,i.subject AS github_id FROM app_user u
                JOIN user_identity i ON i.user_id=u.id AND i.provider='github'
                ORDER BY u.created_at DESC,u.id LIMIT 20 OFFSET ?""", ((page - 1) * 20,))
            return {"items": [dict(r) for r in rows], "total": total}

    return router
