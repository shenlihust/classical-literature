"""有来源的作品创作阶段；只读页面不按邻近年份猜测关联。"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from .db import PROJECT_ROOT, connect
from .importer import digest, insert, stable_id
from .validation import WORK_IDS, require, unique

DEFAULT_INPUT = PROJECT_ROOT / "data/editorial/work-life-context.json"
FIELDS = ("work_id", "person_id", "stage_label", "date_label", "year_min", "year_max",
          "certainty", "summary")


def validate_contexts(db, rows):
    require(set(unique(rows, "work_id")) == set(WORK_IDS), "创作阶段须完整覆盖首批20篇作品")
    for r in rows:
        require(set(r) == set(FIELDS) | {"source_ids", "events"}, "创作阶段字段不完整或含未知字段")
        require(all(r[k] for k in ("stage_label", "date_label", "summary")), "创作阶段说明不能为空")
        require(r["certainty"] in {"dated", "approximate", "disputed", "unknown"}, "系年状态无效")
        lo, hi = r["year_min"], r["year_max"]
        if r["certainty"] in {"unknown", "disputed"}:
            require(lo is None and hi is None, "待考作品不能强定年份")
        else:
            require(type(lo) is int and type(hi) is int and lo <= hi, "创作年份范围无效")
        require(db.execute("SELECT 1 FROM work_authorship WHERE work_id=? AND person_id=? AND role='author'",
                           (r["work_id"], r["person_id"])).fetchone(), "创作阶段作者与作品署名不符")
        require(r["source_ids"] and len(set(r["source_ids"])) == len(r["source_ids"]), "创作阶段须有不重复的来源")
        for sid in r["source_ids"]:
            require(db.execute("SELECT 1 FROM source_document WHERE id=?", (sid,)).fetchone(), "创作阶段来源不存在")
        unique(r["events"])
        for e in r["events"]:
            require(e["relation"] in {"composition", "context"} and e["note"], "关联类型或说明缺失")
            event = db.execute("""SELECT d.year_min,d.year_max FROM event e
                JOIN historical_date d ON d.id=e.start_date_id JOIN event_person ep ON ep.event_id=e.id
                WHERE e.id=? AND ep.person_id=?""", (e["id"], r["person_id"])).fetchone()
            require(event, "关联事件不属于作品作者")
            if e["relation"] == "composition":
                require(lo is not None and lo <= event["year_max"] and hi >= event["year_min"],
                        "创作事件与采用系年不一致")


def verify_context(db, r):
    actual = db.execute("SELECT * FROM work_life_context WHERE work_id=?", (r["work_id"],)).fetchone()
    require(actual and dict(actual) == {**{k: r[k] for k in FIELDS}, "status": "draft"},
            "已有创作阶段与编辑稿不一致，拒绝覆盖")
    evidence = {x[0] for x in db.execute("""SELECT c.source_document_id FROM work_life_evidence e
        JOIN citation c ON c.id=e.citation_id WHERE e.work_id=?""", (r["work_id"],))}
    require(evidence == set(r["source_ids"]), "创作阶段出处不一致，拒绝覆盖")
    actual_events = {tuple(x) for x in db.execute(
        "SELECT event_id,relation,note FROM work_life_event WHERE work_id=?", (r["work_id"],))}
    require(actual_events == {(e["id"], e["relation"], e["note"]) for e in r["events"]},
            "创作阶段事件关联不一致，拒绝覆盖")


def apply_life_context(path, input_path=DEFAULT_INPUT):
    raw = Path(input_path).read_bytes()
    payload = json.loads(raw)
    rows = payload["contexts"]
    with connect(path) as db:
        db.begin_import()
        validate_contexts(db, rows)
        db.connection.exec_driver_sql((PROJECT_ROOT / "db/updates/work-life-context.sql").read_text())
        added = 0
        for r in rows:
            if db.execute("SELECT 1 FROM work_life_context WHERE work_id=?", (r["work_id"],)).fetchone():
                verify_context(db, r)
                continue
            insert(db, "work_life_context", **{k: r[k] for k in FIELDS}, status="draft")
            for sid in r["source_ids"]:
                locator = "创作背景与生平关联：" + r["date_label"]
                cid = stable_id("citation", sid, locator)
                db.execute("""INSERT INTO citation(id,source_document_id,locator,retrieved_at)
                    VALUES (?,?,?,?) ON CONFLICT DO NOTHING""", (cid, sid, locator, payload["checked_on"]))
                insert(db, "work_life_evidence", work_id=r["work_id"], citation_id=cid)
            for e in r["events"]:
                insert(db, "work_life_event", work_id=r["work_id"], event_id=e["id"],
                       relation=e["relation"], note=e["note"])
            insert(db, "revision_log", id=str(uuid.uuid4()), entity_table="work_life_context",
                   entity_id=r["work_id"], revision=payload["revision"], action="editorial_update",
                   actor="ai_editor", reason="用户授权作品与生平联动；编辑稿SHA256=" + digest(raw))
            added += 1
        for r in rows:
            verify_context(db, r)
        db.check_constraints()
        db.commit()
        return {"status": "applied" if added else "reused", "contexts_added": added,
                "contexts_verified": len(rows), "event_links": sum(len(r["events"]) for r in rows)}
