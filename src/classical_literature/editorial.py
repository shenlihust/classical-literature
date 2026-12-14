"""显式合并阅读资料：仅作者介绍、背景/赏析及新增出处；原文版本不可变。"""
from __future__ import annotations

import json
import uuid

from .db import connect
from .importer import (
    PACKAGE_SOURCE,
    Normalizer,
    digest,
    encode,
    import_package,
    insert,
)
from .validation import PACKAGE_FILES, WORK_IDS, require, validate_package
from .verification import verify_connection


def _without(value, keys):
    return {k: v for k, v in value.items() if k not in keys}


def check_reading_scope(old, new):
    """输入白名单之外的任何变化都拒绝，不因用户授权更新文案而覆盖正文。"""
    old_sources = {s["id"]: s for s in old["sources.json"]["sources"]}
    new_sources = {s["id"]: s for s in new["sources.json"]["sources"]}
    require(all(new_sources.get(k) == v for k, v in old_sources.items()), "不能覆盖已有来源")
    require(old["source-texts.private.json"] == new["source-texts.private.json"], "不能修改底本摘录")
    op, np = old["people.json"], new["people.json"]
    require(_without(op, {"persons"}) == _without(np, {"persons"}), "不能修改人物关系或事件")
    require([p["id"] for p in op["persons"]] == [p["id"] for p in np["persons"]], "不能变更人物集合")
    for a, b in zip(op["persons"], np["persons"]):
        require(_without(a, {"author_profile", "source_ids", "revision"}) ==
                _without(b, {"author_profile", "source_ids", "revision"}), "不能修改人物基本事实或状态")
        require(set(a["source_ids"]) <= set(b["source_ids"]), "不能移除人物出处")
        if a["author_profile"]:
            require(b["author_profile"] and
                    _without(a["author_profile"], {"biography", "style_note"}) ==
                    _without(b["author_profile"], {"biography", "style_note"}), "仅可更新生平及风格介绍")
        else:
            require(a == b, "不能改写非作者人物")
        if a != b:
            require(b["revision"] == a["revision"] + 1, "作者修订号须递增一次")
    for wid in WORK_IDS:
        a, b = old[f"{wid}.json"], new[f"{wid}.json"]
        require(_without(a, {"revision", "teaching"}) == _without(b, {"revision", "teaching"}),
                "不能修改原文、拼音、署名或底本信息")
        before, after = ({t["id"]: t for t in w["teaching"]} for w in (a, b))
        require(before.keys() <= after.keys(), "不能删除已有译注或导读")
        for tid, t in after.items():
            if before.get(tid) == t:
                continue
            require(t["kind"] in {"background", "appreciation"}, "仅可更新创作背景和赏析")
            if tid in before:
                require(_without(before[tid], {"content", "source_ids"}) ==
                        _without(t, {"content", "source_ids"}), "不能改动既有教学锚点或类型")
            require(t.get("source_ids"), "新增阅读内容缺少参考资料")
        if a != b:
            require(b["revision"] == a["revision"] + 1, "作品修订号须递增一次")
    return [s for sid, s in new_sources.items() if sid not in old_sources]


def check_timeline_scope(old, new):
    require(all(old[n] == new[n] for n in PACKAGE_FILES
                if n not in {"sources.json", "people.json"}), "年表更新不能修改作品或底本")
    op, np = old["people.json"], new["people.json"]
    require(_without(op, {"events", "places"}) == _without(np, {"events", "places"}),
            "年表更新不能修改人物或关系")
    additions = {}
    for field in ("events", "places"):
        before = {x["id"]: x for x in op.get(field, [])}
        after = {x["id"]: x for x in np.get(field, [])}
        require(all(after.get(k) == v for k, v in before.items()), "年表更新不能覆盖或删除已有记录")
        additions[field] = [v for k, v in after.items() if k not in before]
    before = {x["id"]: x for x in old["sources.json"]["sources"]}
    after = {x["id"]: x for x in new["sources.json"]["sources"]}
    require(all(after.get(k) == v for k, v in before.items()), "不能覆盖已有来源")
    return [v for k, v in after.items() if k not in before], additions


def apply_reading_update(path, directory):
    return _apply_update(path, directory, timeline=False)


def apply_timeline_update(path, directory):
    return _apply_update(path, directory, timeline=True)


def _apply_update(path, directory, *, timeline):
    """用户显式调用才接受候选；正常 import 的保护行为保持不变。"""
    captured = import_package(path, directory)
    if captured["status"] in {"applied", "reused"}:
        return captured
    batch = captured["batch_id"]
    with connect(path) as db:
        db.begin_import()
        current = db.execute("SELECT * FROM imported_package WHERE source_id=?", (PACKAGE_SOURCE,)).fetchone()

        def snapshot(bid):
            rows = db.execute("""SELECT r.* FROM source_record r JOIN import_batch_record b
                ON b.source_record_id=r.id WHERE b.batch_id=?""", (bid,)).fetchall()
            raw = {r["record_key"]: r["payload"].encode() for r in rows}
            return raw, {r["record_key"]: r["id"] for r in rows}

        old_raw, _ = snapshot(current["applied_batch_id"])
        new_raw, records = snapshot(batch)
        old, new = validate_package(old_raw), validate_package(new_raw)
        if timeline:
            additions, timeline_additions = check_timeline_scope(old, new)
        else:
            additions = check_reading_scope(old, new)
        # 拒绝覆盖脱离当前快照的人工编辑或审核状态；所有写入同一事务。
        verify_connection(db, old)
        Normalizer(db, {"sources.json": {"sources": additions},
                        "source-texts.private.json": {"records": []}}, {}).sources_and_texts()
        normalizer = Normalizer(db, new, records)
        changed_people = changed_teaching = 0
        if timeline:
            normalizer.events(timeline_additions["events"], timeline_additions["places"])
            for e in timeline_additions["events"]:
                insert(db, "revision_log", id=str(uuid.uuid4()), entity_table="event",
                       entity_id=e["id"], revision=1, action="editorial_update", actor="ai_editor",
                       reason=f"用户授权增补生平年表；候选批次 {batch}")

        def log(table, key, revision):
            insert(db, "revision_log", id=str(uuid.uuid4()), entity_table=table,
                   entity_id=key, revision=revision, action="editorial_update", actor="ai_editor",
                   reason=f"用户授权完善作者与阅读资料；保留原文及审核状态；候选批次 {batch}")

        for before, p in zip(old["people.json"]["persons"], new["people.json"]["persons"]):
            if before == p:
                continue
            profile = p["author_profile"]
            db.execute("""UPDATE author_profile SET biography=?,style_summary=?,revision=?
                WHERE person_id=?""", (profile["biography"], profile["style_note"], p["revision"], p["id"]))
            db.execute("UPDATE person SET revision=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                       (p["revision"], p["id"]))
            for sid in set(p["source_ids"]) - set(before["source_ids"]):
                insert(db, "person_evidence", person_id=p["id"], citation_id=normalizer.citation(sid))
            insert(db, "person_source_mapping", source_record_id=records["people.json"],
                   person_id=p["id"], mapping_status="editorial_update")
            log("author_profile", p["id"], p["revision"])
            changed_people += 1
        for wid in WORK_IDS:
            before, w = old[f"{wid}.json"], new[f"{wid}.json"]
            if before == w:
                continue
            existing = {t["id"]: t for t in before["teaching"]}
            for t in w["teaching"]:
                previous = existing.get(t["id"])
                if previous == t:
                    continue
                if previous:
                    require(set(previous.get("source_ids", [])) <= set(t["source_ids"]),
                            "不能移除既有教学出处")
                    db.execute("UPDATE teaching_content SET content=?,revision=? WHERE id=?",
                               (t["content"], w["revision"], t["id"]))
                else:
                    insert(db, "teaching_content", id=t["id"], work_version_id=w["version"]["id"],
                           kind=t["kind"], term=t.get("term"), content=t["content"],
                           method=t["method"], revision=w["revision"], status=t["status"])
                    for i, a in enumerate(t["anchors"]):
                        insert(db, "teaching_anchor", teaching_content_id=t["id"],
                               segment_id=a["segment_id"], work_version_id=w["version"]["id"],
                               start_offset=a["start"], end_offset=a["end"], sequence=i)
                for sid in set(t["source_ids"]) - set((previous or {}).get("source_ids", [])):
                    insert(db, "teaching_evidence", teaching_content_id=t["id"],
                           citation_id=normalizer.citation(sid),
                           note="背景事实参考；赏析为结合原文的AI综合解读，并非来源原话")
                log("teaching_content", t["id"], w["revision"])
                changed_teaching += 1
            db.execute("UPDATE work SET revision=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                       (w["revision"], wid))
            insert(db, "work_source_mapping", source_record_id=records[f"{wid}.json"],
                   work_id=wid, work_version_id=w["version"]["id"], mapping_status="editorial_update")
        verification = verify_connection(db, new)
        fingerprint = digest(encode([(n, digest(new_raw[n])) for n in PACKAGE_FILES]).encode())
        db.execute("""UPDATE imported_package SET applied_batch_id=?,fingerprint=?,imported_at=CURRENT_TIMESTAMP
            WHERE source_id=?""", (batch, fingerprint, PACKAGE_SOURCE))
        db.execute("UPDATE revision_candidate SET status='accepted' WHERE batch_id=?", (batch,))
        result = {"status": "applied", "batch_id": batch, "authors_updated": changed_people,
                  "reading_items_updated": changed_teaching, "sources_added": len(additions),
                  "verification": verification}
        if timeline:
            result.update(events_added=len(timeline_additions["events"]),
                          places_added=len(timeline_additions["places"]))
        db.execute("UPDATE import_batch SET status='applied',summary=?,finished_at=CURRENT_TIMESTAMP WHERE id=?",
                   (json.dumps(result, ensure_ascii=False), batch))
        db.commit()
        return result
