import json

import pytest
from fastapi.testclient import TestClient

from classical_literature.app import create_app
from classical_literature.db import connect
from classical_literature.life_context import DEFAULT_INPUT, apply_life_context
from classical_literature.validation import PackageError


def test_bidirectional_context_dates_and_unknowns(loaded_db):
    assert apply_life_context(loaded_db)["contexts_added"] == 20
    assert apply_life_context(loaded_db)["status"] == "reused"
    c = TestClient(create_app(loaded_db, preview=True), base_url="http://127.0.0.1")
    for i in range(1, 21):
        w = c.get(f"/api/works/W{i:02}").json()
        context = w["life_context"]
        assert context["work_id"] == w["id"] and context["sources"]
        person = c.get(f'/api/authors/{context["person_id"]}').json()
        assert w["id"] in {x["work_id"] for x in person["creations"]}
    w = c.get("/api/works/W10").json()["life_context"]
    assert w["year_min"] == 1082 and "黄州" in w["stage_label"]
    assert next(e for e in w["events"] if e["id"] == "TL170")["relation"] == "composition"
    assert next(e for e in w["events"] if e["id"] == "TL008")["relation"] == "context"
    p = c.get("/api/authors/P01").json()
    assert next(w for e in p["events"] if e["id"] == "TL008"
                for w in e["works"] if w["id"] == "W10")["relation"] == "context"
    unknown = c.get("/api/works/W07").json()["life_context"]
    assert unknown["year_min"] is None
    year = c.get("/api/timeline?authors=P08&year=744").json()["items"][0]
    assert not year["creations"]  # 辋川经营不等于鹿柴成诗
    year = c.get("/api/timeline?authors=P07&year=767").json()["items"][0]
    assert year["creations"][0]["work_id"] == "W05"
    c = TestClient(create_app(loaded_db, preview=False), base_url="http://127.0.0.1")
    with connect(loaded_db) as db:
        # 仅隔离测试库：构造已完成终审的作品以检测关联内容的独立可见性。
        db.execute("""UPDATE work_review SET reviewer_kind='human',reviewer_name='test reviewer',
            status='approved' WHERE work_version_id='W10-v1'""")
        db.execute("UPDATE work_version SET status='published' WHERE work_id='W10'")
        db.execute("UPDATE work SET status='published' WHERE id='W10'")
        db.execute("UPDATE person SET status='published' WHERE id='P01'")
        db.commit()
    assert c.get("/api/works/W10").json()["life_context"] is None  # 草稿阶段不可泄漏
    with connect(loaded_db) as db:
        db.execute("UPDATE work_life_context SET status='published' WHERE work_id='W10'")
        db.commit()
    assert c.get("/api/works/W10").json()["life_context"]["events"] == []  # 草稿事件不可泄漏


def test_context_import_preserves_manual_changes(loaded_db):
    apply_life_context(loaded_db)
    with connect(loaded_db) as db:
        db.execute("UPDATE work_life_context SET summary='人工校订' WHERE work_id='W10'")
        db.commit()
    with pytest.raises(PackageError, match="拒绝覆盖"):
        apply_life_context(loaded_db)
    with connect(loaded_db, readonly=True) as db:
        assert db.execute("SELECT summary FROM work_life_context WHERE work_id='W10'").fetchone()[0] == "人工校订"


def test_context_rejects_false_dates_and_wrong_authors(loaded_db, tmp_path):
    data = json.loads(DEFAULT_INPUT.read_text())
    target = tmp_path / "context.json"
    data["contexts"][0]["year_min"] = data["contexts"][0]["year_max"] = 726
    target.write_text(json.dumps(data))
    with pytest.raises(PackageError, match="不能强定年份"):
        apply_life_context(loaded_db, target)
    data = json.loads(DEFAULT_INPUT.read_text())
    data["contexts"][0]["events"] = [{"id": "TL170", "relation": "context", "note": "错误跨作者"}]
    target.write_text(json.dumps(data))
    with pytest.raises(PackageError, match="不属于作品作者"):
        apply_life_context(loaded_db, target)
    with connect(loaded_db, readonly=True) as db:
        assert db.execute("SELECT count(*) FROM work_life_context").fetchone()[0] == 0
