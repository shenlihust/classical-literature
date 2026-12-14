import json
import shutil
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import SAMPLES

from classical_literature.db import connect, initialize
from classical_literature.importer import Normalizer, import_package
from classical_literature.validation import PackageError
from classical_literature.verification import verify_database


def test_full_import_and_exact_roundtrip(loaded_db):
    result = verify_database(loaded_db, SAMPLES)
    assert result["pronunciation"] == 4412
    assert result["teaching_anchor"] == 522
    with connect(loaded_db, readonly=True) as db:
        assert db.execute("SELECT count(*) FROM source_record").fetchone()[0] == 23
        assert db.execute("SELECT count(*) FROM work WHERE status='published'").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM person_fact_evidence").fetchone()[0] == 4
        assert db.execute("SELECT count(*) FROM historical_date WHERE month IS NOT NULL").fetchone()[0] == 0
        assert db.execute("SELECT birth_date_id,death_date_id FROM person WHERE id='P05'").fetchone()[:] == (None, None)
        assert db.execute("SELECT count(*) FROM pronunciation WHERE character='𫓩'").fetchone()[0] == 2


def test_import_is_idempotent(loaded_db):
    before = verify_database(loaded_db, SAMPLES)
    result = import_package(loaded_db, SAMPLES)
    assert result["status"] == "reused"
    assert result["canonical_rows_changed"] == 0
    assert verify_database(loaded_db, SAMPLES) == before
    with connect(loaded_db, readonly=True) as db:
        assert db.execute("SELECT count(*) FROM source_record").fetchone()[0] == 23
        assert db.execute("SELECT count(*) FROM revision_log").fetchone()[0] == 20


def test_changed_source_staged_without_overwriting_review(loaded_db, tmp_path):
    altered = tmp_path / "changed"
    shutil.copytree(SAMPLES, altered)
    work_path = altered / "W08.json"
    work = json.loads(work_path.read_text())
    work["teaching"][-1]["content"] += " 测试上游新稿。"
    work_path.write_text(json.dumps(work, ensure_ascii=False))
    with connect(loaded_db) as db:
        db.execute("UPDATE work SET status='reviewing' WHERE id='W08'")
        db.commit()
    result = import_package(loaded_db, altered)
    assert result["status"] == "candidate" and result["changed_files"] == ["W08.json"]
    with connect(loaded_db, readonly=True) as db:
        assert db.execute("SELECT status FROM work WHERE id='W08'").fetchone()[0] == "reviewing"
        assert db.execute("SELECT content FROM teaching_content WHERE id='W08-v1-guide'").fetchone()[0] != work["teaching"][-1]["content"]
        assert db.execute("SELECT count(*) FROM source_record").fetchone()[0] == 24
        assert db.execute("SELECT count(*) FROM revision_candidate").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM work_version").fetchone()[0] == 20
    # 重跑原始快照也不把当前reviewing状态重置成draft。
    assert import_package(loaded_db, SAMPLES)["status"] == "reused"


def test_invalid_package_keeps_trace_and_no_content(empty_db, tmp_path):
    altered = tmp_path / "invalid"
    shutil.copytree(SAMPLES, altered)
    path = altered / "W17.json"
    work = json.loads(path.read_text())
    work["pronunciations"][1]["tokens"][0]["start"] = 99
    path.write_text(json.dumps(work, ensure_ascii=False))
    with pytest.raises(PackageError, match="码点"):
        import_package(empty_db, altered)
    with connect(empty_db, readonly=True) as db:
        assert db.execute("SELECT count(*) FROM work").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM source_record").fetchone()[0] == 23
        assert db.execute("SELECT status FROM import_batch").fetchone()[0] == "failed"
        assert db.execute("SELECT error FROM import_batch").fetchone()[0]


def test_failure_midway_rolls_back_every_normalized_table(empty_db, monkeypatch):
    def fail(self):
        raise RuntimeError("injected failure after works")
    monkeypatch.setattr(Normalizer, "events_and_relations", fail)
    with pytest.raises(RuntimeError, match="injected"):
        import_package(empty_db, SAMPLES)
    with connect(empty_db, readonly=True) as db:
        for table in ("person", "work", "pronunciation", "source_document", "imported_package"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM source_record").fetchone()[0] == 23
        assert db.execute("SELECT status FROM import_batch").fetchone()[0] == "failed"


def test_concurrent_imports_apply_once(empty_db):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: import_package(empty_db, SAMPLES), range(2)))
    assert sorted(r["status"] for r in results) == ["applied", "reused"]
    assert verify_database(empty_db, SAMPLES)["work"] == 20


def test_unknown_database_is_not_modified(isolated_db):
    path = isolated_db
    with connect(path) as db:
        db.execute("CREATE TABLE unrelated(id INTEGER)")
        db.commit()
    with pytest.raises(ValueError, match="空数据库"):
        initialize(path)
    with connect(path, readonly=True) as db:
        assert [r[0] for r in db.execute("SELECT tablename FROM pg_tables WHERE schemaname=current_schema()")] == ["unrelated"]


def test_initialization_refuses_existing_content(loaded_db):
    with pytest.raises(ValueError, match="空数据库"):
        initialize(loaded_db)
    assert verify_database(loaded_db, SAMPLES)["work"] == 20
