import json
import shutil

import pytest
from conftest import SAMPLES

from classical_literature.db import connect
from classical_literature.editorial import apply_reading_update, apply_timeline_update
from classical_literature.validation import PackageError
from classical_literature.verification import verify_database


def candidate(tmp_path):
    target = tmp_path / "reading-update"
    shutil.copytree(SAMPLES, target)
    return target


def change(path, edit):
    data = json.loads(path.read_text())
    edit(data)
    path.write_text(json.dumps(data, ensure_ascii=False))


def test_explicit_reading_update_roundtrip_preserves_text_and_is_idempotent(loaded_db, tmp_path):
    target = candidate(tmp_path)

    def author(data):
        p = data["persons"][0]
        p["author_profile"]["biography"] += "\n\n测试增补阅读材料。"
        p["revision"] += 1

    def work(data):
        data["revision"] += 1
        t = next(t for t in data["teaching"] if t["kind"] == "appreciation")
        t["content"] += "\n\n测试修订赏析。"

    change(target / "people.json", author)
    change(target / "W10.json", work)
    before = verify_database(loaded_db, SAMPLES)
    with connect(loaded_db, readonly=True) as db:
        original = db.execute("SELECT display_text FROM work_version WHERE id='W10-v1'").fetchone()[0]
    result = apply_reading_update(loaded_db, target)
    assert result["authors_updated"] == result["reading_items_updated"] == 1
    assert verify_database(loaded_db, target) == before
    assert apply_reading_update(loaded_db, target)["status"] == "reused"
    with connect(loaded_db, readonly=True) as db:
        assert db.execute("SELECT display_text FROM work_version WHERE id='W10-v1'").fetchone()[0] == original
        assert db.execute("SELECT count(*) FROM work WHERE status='published'").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM revision_candidate WHERE status='accepted'").fetchone()[0] == 2


def test_reading_update_rejects_translation_changes_without_partial_writes(loaded_db, tmp_path):
    target = candidate(tmp_path)

    def work(data):
        data["revision"] += 1
        next(t for t in data["teaching"] if t["kind"] == "translation")["content"] += "改译文。"

    change(target / "W10.json", work)
    with pytest.raises(PackageError, match="仅可更新创作背景和赏析"):
        apply_reading_update(loaded_db, target)
    assert verify_database(loaded_db, SAMPLES)["result"] == "PASS"
    with connect(loaded_db, readonly=True) as db:
        assert db.execute("SELECT count(*) FROM revision_candidate WHERE status='accepted'").fetchone()[0] == 0


def test_reading_update_does_not_overwrite_manual_edits(loaded_db, tmp_path):
    target = candidate(tmp_path)

    def author(data):
        p = data["persons"][0]
        p["author_profile"]["biography"] += "候选内容。"
        p["revision"] += 1

    change(target / "people.json", author)
    with connect(loaded_db) as db:
        db.execute("UPDATE author_profile SET biography='人工补充' WHERE person_id='P01'")
        db.commit()
    with pytest.raises(PackageError, match="作者简介"):
        apply_reading_update(loaded_db, target)
    with connect(loaded_db, readonly=True) as db:
        assert db.execute("SELECT biography FROM author_profile WHERE person_id='P01'").fetchone()[0] == "人工补充"


def timeline_candidate(tmp_path):
    target = candidate(tmp_path)

    def add(data):
        data["events"].append({
            "id": "test-timeline", "title": "测试补充事件", "description": "测试详情",
            "date": {"year_min": 1082, "year_max": 1082, "precision": "year",
                     "calendar": "common_era_year", "source_id": "SW10"},
            "person_ids": ["P01"], "source_ids": ["SW10"],
            "evidence": [{"source_id": "SW10", "locator": "测试出处定位"}],
            "place_ids": ["place:黄州"], "work_ids": ["W10"],
            "time_semantics": "event", "status": "draft",
        })

    change(target / "people.json", add)
    return target


def test_timeline_append_roundtrip_and_api(loaded_db, tmp_path):
    from classical_literature.repository import Catalog

    target = timeline_candidate(tmp_path)
    before = verify_database(loaded_db, SAMPLES)
    result = apply_timeline_update(loaded_db, target)
    assert result["events_added"] == 1
    assert result["places_added"] == 0
    assert verify_database(loaded_db, target)["result"] == "PASS"
    assert apply_timeline_update(loaded_db, target)["status"] == "reused"
    with connect(loaded_db, readonly=True) as db:
        person = Catalog(db, preview=True).person("P01")
        event = next(e for e in person["events"] if e["id"] == "test-timeline")
        assert event["description"] == "测试详情"
        assert event["places"][0]["historical_name"] == "黄州"
        assert event["works"][0]["id"] == "W10"
        assert event["sources"][0]["locator"] == "测试出处定位"
        assert db.execute("SELECT count(*) FROM event WHERE status='published'").fetchone()[0] == 0
    assert result["verification"]["segment"] == before["segment"]


def test_timeline_append_rejects_overwrite(loaded_db, tmp_path):
    target = timeline_candidate(tmp_path)
    change(target / "people.json", lambda d: d["events"][0].update(title="覆盖原事件"))
    with pytest.raises(PackageError, match="不能覆盖或删除"):
        apply_timeline_update(loaded_db, target)
    assert verify_database(loaded_db, SAMPLES)["result"] == "PASS"


def test_timeline_append_preserves_manual_event_edit(loaded_db, tmp_path):
    target = timeline_candidate(tmp_path)
    with connect(loaded_db) as db:
        db.execute("UPDATE event SET description='人工修订' WHERE id='E01'")
        db.commit()
    with pytest.raises(PackageError, match="事件元数据"):
        apply_timeline_update(loaded_db, target)
    with connect(loaded_db, readonly=True) as db:
        assert db.execute("SELECT description FROM event WHERE id='E01'").fetchone()[0] == "人工修订"
        assert db.execute("SELECT count(*) FROM event WHERE id='test-timeline'").fetchone()[0] == 0
