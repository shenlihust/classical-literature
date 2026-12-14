from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from classical_literature import accounts
from classical_literature.accounts import AuthConfig, apply_account_schema, digest, set_role
from classical_literature.app import create_app
from classical_literature.db import SCHEMA_FILE, connect

CONFIG = AuthConfig("http://127.0.0.1:3221", "test-client", "test-secret")
WRITE = {"Origin": CONFIG.origin, "X-Classical-Request": "1"}


def client(db, preview=True, config=CONFIG):
    return TestClient(create_app(db, preview=preview, auth_config=config),
                      base_url=CONFIG.origin, follow_redirects=False)


def start(c, return_to="/favorites"):
    response = c.get("/api/auth/github/start", params={"return_to": return_to})
    assert response.status_code == 303
    params = parse_qs(urlsplit(response.headers["location"]).query)
    assert params["code_challenge_method"] == ["S256"]
    assert len(params["code_challenge"][0]) == 43
    assert "HttpOnly" in response.headers["set-cookie"]
    return params["state"][0]


def login(c, monkeypatch, subject=123, name="测试读者", return_to="/favorites"):
    async def profile(config, code, verifier):
        assert config == CONFIG and code == "valid-code" and len(verifier) >= 43
        return {"id": subject, "login": f"reader-{subject}", "name": name}
    monkeypatch.setattr(accounts, "github_profile", profile)
    state = start(c, return_to)
    response = c.get("/api/auth/github/callback", params={"state": state, "code": "valid-code"})
    assert response.status_code == 303
    assert response.headers["location"].startswith(CONFIG.origin)
    return c.get("/api/auth/me").json()["user"]


def test_guest_and_unconfigured_login_keep_content_available(loaded_db):
    c = client(loaded_db, config=AuthConfig(CONFIG.origin, "", ""))
    assert c.get("/api/auth/me").json() == {"user": None, "github_enabled": False}
    assert c.get("/api/works/W08").status_code == 200
    assert c.get("/api/auth/github/start").headers["location"].endswith("error=unavailable")
    assert c.get("/api/favorites/works").status_code == 401
    assert c.get("/api/admin/users").status_code == 401
    assert c.put("/api/favorites/works/W08", headers=WRITE).status_code == 401


def test_oauth_state_is_browser_bound_expires_and_cannot_replay(loaded_db, monkeypatch):
    c, other = client(loaded_db), client(loaded_db)
    state = start(c)
    params = {"state": state, "code": "valid-code"}
    assert other.get("/api/auth/github/callback", params=params).headers["location"].endswith("error=expired")
    async def profile(*args):
        return {"id": 123, "login": "reader", "name": "读者"}
    monkeypatch.setattr(accounts, "github_profile", profile)
    response = c.get("/api/auth/github/callback", params=params)
    assert response.headers["location"] == CONFIG.origin + "/favorites"
    assert c.get("/api/auth/github/callback", params=params).headers["location"].endswith("error=expired")
    state = start(c)
    with connect(loaded_db) as db:
        db.execute("UPDATE oauth_attempt SET expires_at=CURRENT_TIMESTAMP-INTERVAL '1 minute'")
        db.commit()
    assert c.get("/api/auth/github/callback", params={"state": state, "code": "x"}).headers["location"].endswith("error=expired")


def test_cancelled_and_failed_oauth_do_not_create_accounts(loaded_db, monkeypatch):
    c = client(loaded_db)
    state = start(c)
    assert c.get("/api/auth/github/callback", params={"state": state, "error": "access_denied"}).headers["location"].endswith("error=cancelled")
    async def broken(*args):
        raise httpx.ConnectError("upstream unavailable")
    monkeypatch.setattr(accounts, "github_profile", broken)
    state = start(c)
    assert c.get("/api/auth/github/callback", params={"state": state, "code": "x"}).headers["location"].endswith("error=github")
    with connect(loaded_db, readonly=True) as db:
        assert db.execute("SELECT count(*) FROM app_user").fetchone()[0] == 0


def test_identity_roles_session_rotation_and_logout(loaded_db, monkeypatch):
    c = client(loaded_db)
    first = login(c, monkeypatch)
    assert first["role"] == "user"
    assert c.get("/api/admin/users").status_code == 403
    old_token = c.cookies.get(accounts.SESSION_COOKIE)
    renamed = login(c, monkeypatch, name="新昵称")
    assert renamed["id"] == first["id"] and renamed["display_name"] == "新昵称"
    assert c.cookies.get(accounts.SESSION_COOKIE) != old_token
    with connect(loaded_db, readonly=True) as db:
        assert db.execute("SELECT count(*) FROM app_user").fetchone()[0] == 1
        assert db.execute("SELECT 1 FROM user_session WHERE token_hash=?", (digest(old_token),)).fetchone() is None
        assert db.execute("SELECT token_hash FROM user_session").fetchone()[0] != c.cookies.get(accounts.SESSION_COOKIE)
    set_role(loaded_db, 123, "admin")
    assert c.get("/api/auth/me").json()["user"]["role"] == "admin"
    assert c.get("/api/admin/users").json()["total"] == 1
    with pytest.raises(ValueError, match="最后一位"):
        set_role(loaded_db, 123, "user")
    assert c.post("/api/auth/logout").status_code == 403
    assert c.post("/api/auth/logout", headers=WRITE).status_code == 200
    assert c.get("/api/auth/me").json()["user"] is None
    assert c.get("/api/admin/users").status_code == 401


def test_favorites_are_idempotent_private_and_csrf_protected(loaded_db, monkeypatch):
    a, b = client(loaded_db), client(loaded_db)
    login(a, monkeypatch, 123)
    login(b, monkeypatch, 456)
    for kind, item in (("works", "W08"), ("authors", "P01")):
        url = f"/api/favorites/{kind}/{item}"
        assert a.put(url).status_code == 403
        assert a.put(url, headers={**WRITE, "Origin": "https://evil.example"}).status_code == 403
        for _ in range(2):
            assert a.put(url, headers=WRITE).json() == {"saved": True}
        assert a.get(url).json() == {"saved": True}
        assert b.get(url).json() == {"saved": False}
        assert a.get(f"/api/favorites/{kind}").json()["total"] == 1
        assert b.get(f"/api/favorites/{kind}").json()["total"] == 0
        assert b.delete(url, headers=WRITE).status_code == 200
        assert a.get(url).json()["saved"] is True
        assert a.delete(url, headers=WRITE).json() == {"saved": False}
        assert a.delete(url, headers=WRITE).status_code == 200
    assert a.put("/api/favorites/works/missing", headers=WRITE).status_code == 404
    assert a.put("/api/favorites/invalid/W08", headers=WRITE).status_code == 404
    assert a.get("/api/favorites/works?page=0").status_code == 422


def test_published_favorites_never_expose_drafts(loaded_db, monkeypatch):
    preview = client(loaded_db)
    login(preview, monkeypatch)
    for kind, item in (("works", "W08"), ("authors", "P01")):
        assert preview.put(f"/api/favorites/{kind}/{item}", headers=WRITE).status_code == 200
    public = client(loaded_db, preview=False)
    public.cookies.update(preview.cookies)
    for kind, item in (("works", "W08"), ("authors", "P01")):
        assert public.get(f"/api/favorites/{kind}").json()["items"] == []
        assert public.put(f"/api/favorites/{kind}/{item}", headers=WRITE).status_code == 404
        assert public.get(f"/api/favorites/{kind}/{item}").status_code == 404
    assert public.get("/api/auth/me").headers["cache-control"] == "no-store"


def test_expired_sessions_and_role_demotion_take_effect_immediately(loaded_db, monkeypatch):
    a, b = client(loaded_db), client(loaded_db)
    login(a, monkeypatch, 123)
    login(b, monkeypatch, 456)
    set_role(loaded_db, 123, "admin")
    set_role(loaded_db, 456, "admin")
    set_role(loaded_db, 123, "user")
    assert a.get("/api/admin/users").status_code == 403
    assert b.get("/api/admin/users").status_code == 200
    with connect(loaded_db) as db:
        db.execute("UPDATE user_session SET expires_at=CURRENT_TIMESTAMP-INTERVAL '1 minute'")
        db.commit()
    assert b.get("/api/admin/users").status_code == 401


@pytest.mark.parametrize("value", ["https://evil.example", "//evil.example", "/\\evil.example", "/%2f%2fevil.example", "/\nevil"])
def test_return_path_cannot_redirect_off_site(value):
    assert accounts.safe_return(value) == "/favorites"


def test_schema_command_checks_target_and_is_idempotent(loaded_db):
    with connect(loaded_db, readonly=True) as db:
        database, schema = db.execute("SELECT current_database(),current_schema()").fetchone()
        count = db.execute("SELECT count(*) FROM work").fetchone()[0]
    with pytest.raises(ValueError, match="不一致"):
        apply_account_schema(loaded_db, database, "wrong_schema")
    assert apply_account_schema(loaded_db, database, schema)["changed"] is False
    with connect(loaded_db, readonly=True) as db:
        assert db.execute("SELECT count(*) FROM work").fetchone()[0] == count


def test_https_required_except_loopback(monkeypatch):
    monkeypatch.setenv("SITE_ORIGIN", "http://example.com")
    with pytest.raises(ValueError, match="HTTPS"):
        AuthConfig.from_env()
    monkeypatch.setenv("SITE_ORIGIN", "https://example.com/path")
    with pytest.raises(ValueError):
        AuthConfig.from_env()


def test_upgrade_adds_tables_without_reinitializing_content(isolated_db):
    with connect(isolated_db) as db:
        db.connection.exec_driver_sql(SCHEMA_FILE.read_text().split("-- BEGIN ACCOUNT SCHEMA")[0])
        database, schema = db.execute("SELECT current_database(),current_schema()").fetchone()
        db.commit()
    assert apply_account_schema(isolated_db, database, schema)["changed"] is True
    assert apply_account_schema(isolated_db, database, schema)["changed"] is False


def test_github_exchange_sends_pkce_and_reads_authenticated_identity(monkeypatch):
    import asyncio

    seen = []
    def handler(request):
        seen.append(request)
        if request.url.host == "github.com":
            data = parse_qs(request.content.decode())
            assert data["code_verifier"] == ["verifier"]
            assert data["redirect_uri"] == [CONFIG.callback]
            assert data["client_secret"] == [CONFIG.client_secret]
            return httpx.Response(200, json={"access_token": "test-token"})
        assert str(request.url) == "https://api.github.com/user"
        assert request.headers["authorization"] == "Bearer test-token"
        return httpx.Response(200, json={"id": 123, "login": "reader"})
    original = httpx.AsyncClient
    monkeypatch.setattr(accounts.httpx, "AsyncClient", lambda **kwargs: original(
        transport=httpx.MockTransport(handler), **kwargs))
    assert asyncio.run(accounts.github_profile(CONFIG, "code", "verifier"))["id"] == 123
    assert len(seen) == 2


def test_https_login_cookies_are_secure(loaded_db):
    c = client(loaded_db, preview=False, config=AuthConfig("https://poems.example", "client", "secret"))
    response = c.get("/api/auth/github/start")
    assert "Secure" in response.headers["set-cookie"]
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=lax" in response.headers["set-cookie"]
