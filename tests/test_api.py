import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError

from classical_literature.app import create_app
from classical_literature.db import connect
from classical_literature.timeline import age_at_year, format_year


def client(path, preview=True):
    return TestClient(create_app(path, preview=preview), base_url="http://127.0.0.1")


def test_api_reads_all_normalized_content_and_never_raw_payloads(loaded_db):
    c = client(loaded_db)
    assert c.get("/api/works?page_size=30").json()["total"] == 20
    assert len(c.get("/api/authors").json()["items"]) == 10
    filters = c.get("/api/filters")
    assert filters.status_code == 200
    assert "七言绝句" in filters.json()["forms"]
    assert "北宋" in filters.json()["dynasties"]
    for i in range(1, 21):
        response = c.get(f"/api/works/W{i:02}")
        assert response.status_code == 200
        work = response.json()
        assert "\n".join(p["text"] for p in work["paragraphs"]) == work["display_text"]
        assert all(p["translations"] for p in work["paragraphs"])
        assert work["title_segment"]["units"] and work["sources"]
        assert len(work["backgrounds"]) == len(work["appreciations"]) == 1
        assert work["backgrounds"][0]["sources"] and work["appreciations"][0]["sources"]
        for private in ("payload", "original_text", "source_html", "proofreading_json"):
            assert f'"{private}":' not in response.text
    assert c.get("/api/works?q=苏轼").json()["total"] == 4
    assert c.get("/api/works?q=陶潜").json()["total"] == 2
    assert c.get("/api/works?kind=prose").json()["total"] > 0
    assert c.get("/api/works?q=不存在的诗句").json()["total"] == 0
    assert c.get("/api/works?page=0").status_code == 422
    assert c.get("/api/works/W99").status_code == 404
    assert c.get("/api/works/W08").headers["x-robots-tag"] == "noindex, nofollow"


def test_default_published_mode_does_not_expose_drafts(loaded_db):
    c = client(loaded_db, preview=False)
    assert c.get("/api/meta").json()["works"] == 0
    assert c.get("/api/home").json()["featured"] is None
    assert c.get("/api/works").json()["items"] == []
    assert c.get("/api/authors").json()["items"] == []
    assert c.get("/api/filters?kind=prose").json()["authors"] == []
    assert c.get("/api/filters?kind=prose").json()["forms"] == []
    assert c.get("/api/timeline").json()["items"] == []
    assert c.get("/api/works/W08").status_code == 404
    assert c.get("/api/authors/P01").status_code == 404
    assert client(loaded_db).get("/api/meta", headers={"host": "external.example"}).status_code == 400


def test_filter_options_follow_content_type_and_published_visibility(loaded_db):
    c = client(loaded_db)
    poetry = c.get("/api/filters?kind=poetry").json()
    prose = c.get("/api/filters?kind=prose").json()
    assert "七言绝句" in poetry["forms"]
    assert "七言绝句" not in prose["forms"]
    assert "记" in prose["forms"]
    assert "记" not in poetry["forms"]
    assert "P06" in {a["id"] for a in poetry["authors"]}
    assert "P06" not in {a["id"] for a in prose["authors"]}
    for kind in ("poetry", "poem", "ci", "prose"):
        options = c.get(f"/api/filters?kind={kind}").json()
        for author in options["authors"]:
            assert c.get("/api/works", params={"kind": kind, "author": author["id"]}).json()["total"] > 0
        for form in options["forms"]:
            assert c.get("/api/works", params={"kind": kind, "form": form}).json()["total"] > 0
        for dynasty in options["dynasty_groups"]:
            assert c.get("/api/works", params={"kind": kind, "dynasty": dynasty}).json()["total"] > 0
    assert c.get("/api/filters?kind=invalid").status_code == 422


def test_timeline_compares_real_years_and_approximate_ages(loaded_db):
    c = client(loaded_db)
    same_year = c.get("/api/timeline?authors=P01,P02,P03&year=1057").json()
    assert [p["age"] for p in same_year["items"]] == [20, 18, 48]
    same_age = c.get("/api/timeline?authors=P01,P02,P03&mode=age&age=20").json()
    assert [p["year"] for p in same_age["items"]] == [1057, 1059, 1029]
    assert c.get("/api/timeline?authors=P01&year=1101").json()["items"][0]["state"] == "death_year_uncertain"
    assert c.get("/api/timeline?authors=P01&year=1102").json()["items"][0]["state"] == "deceased"
    assert c.get("/api/timeline?authors=P01&year=1000").json()["items"][0]["state"] == "not_born"


def test_unknown_and_bce_years_are_not_fabricated():
    assert format_year(0) == "公元前1年"
    assert format_year(-1) == "公元前2年"
    assert age_at_year(None, None, 1057)["state"] == "unknown"
    assert age_at_year({"year_min": 700, "year_max": 702}, None, 701)["state"] == "birth_year_uncertain"


def test_readonly_connection_rejects_writes(loaded_db):
    with connect(loaded_db, readonly=True) as db:
        with pytest.raises(DBAPIError, match="read-only"):
            db.execute("UPDATE person SET display_name='错误覆盖' WHERE id='P01'")
