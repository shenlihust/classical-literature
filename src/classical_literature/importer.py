"""白名单内容包导入：原始记录留痕，规范化内容事务写入，差异只进入候选。"""
from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from .db import check_schema, connect
from .validation import PACKAGE_FILES, WORK_IDS, read_package, validate_package

PACKAGE_SOURCE = "curated:classical-literature:first20"
PACKAGE_REVISION = "v1"
FORM_ALIASES = {"五言绝句": "五绝", "七言绝句": "七绝", "五言律诗": "五律", "七言律诗": "七律"}
RELATIONS = {
    "father_of": ("父亲", 1, "子女", "kinship"),
    "mother_of": ("母亲", 1, "子女", "kinship"),
    "siblings": ("兄弟姐妹", 0, "兄弟姐妹", "kinship"),
    "spouses": ("配偶", 0, "配偶", "kinship"),
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def stable_id(prefix: str, *parts) -> str:
    return prefix + ":" + digest(encode(parts).encode())[:24]


def insert(db, table, **values):
    # table/column names originate only from the application, values are always bound parameters.
    columns = ",".join(values)
    parameters = ",".join("?" for _ in values)
    db.execute(f"INSERT INTO {table} ({columns}) VALUES ({parameters})", tuple(values.values()))


class Normalizer:
    def __init__(self, db, package, records, *, work_ids=WORK_IDS, package_source=PACKAGE_SOURCE):
        self.db = db
        self.package = package
        self.records = records
        self.work_ids = work_ids
        self.package_source = package_source
        self.sources = {s["id"]: s for s in package["sources.json"]["sources"]}

    def citation(self, sid, locator=None):
        locator = locator or self.sources[sid]["locator"]
        cid = stable_id("citation", sid, locator)
        self.db.execute(
            """INSERT INTO citation(id,source_document_id,locator,retrieved_at)
            VALUES (?,?,?,?) ON CONFLICT DO NOTHING""", (cid, sid, locator, self.sources[sid]["checked_on"])
        )
        return cid

    def date(self, key, value):
        if value is None:
            return None
        insert(self.db, "historical_date", id=key, original_text=value.get("original_text"),
               calendar="astronomical_year", year_min=value["year_min"],
               year_max=value["year_max"], month=value.get("month"), day=value.get("day"),
               precision=value["precision"], certainty=value.get("certainty", "year_only"),
               citation_id=self.citation(value["source_id"]),
               conversion_note="输入为公元年，正整数不变；未知月日保持空，不据年号猜测具体日期。")
        return key

    def sources_and_texts(self):
        for s in self.sources.values():
            url = urlsplit(s["url"])
            sid = "website:" + url.netloc.lower()
            self.db.execute(
                """INSERT INTO source(id,name,base_url,source_kind,access_method)
                VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING""",
                (sid, url.netloc, f"{url.scheme}://{url.netloc}", "website", "document_reference"),
            )
            insert(self.db, "source_document", id=s["id"], source_id=sid, title=s["title"],
                   url=s["url"], external_id=s["id"], version=s.get("version"),
                   license_note=s.get("usage_note", ""), rights_status="reference_only",
                   capture_kind=s["capture_kind"], snapshot_complete=int(s["snapshot_complete"]),
                   checked_on=s["checked_on"],
                   metadata_json=encode({k: v for k, v in s.items() if k not in
                       {"id", "title", "url", "version", "usage_note", "capture_kind",
                        "snapshot_complete", "checked_on", "locator"}}))
            self.citation(s["id"])
        for r in self.package["source-texts.private.json"]["records"]:
            insert(self.db, "source_text", source_document_id=r["source_id"],
                   original_text=r["text"], script=r["script"], capture_method=r["capture_method"],
                   source_html_sha256=r.get("source_html_sha256"), access_scope=r["access_scope"],
                   metadata_json=encode({k: v for k, v in r.items() if k not in
                       {"source_id", "text", "script", "capture_method", "source_html_sha256",
                        "access_scope"}}))

    def persons(self):
        for p in self.package["people.json"]["persons"]:
            born = self.date(p["id"] + ":birth", p["birth"])
            died = self.date(p["id"] + ":death", p["death"])
            insert(self.db, "person", id=p["id"], display_name=p["name"],
                   name_pinyin=p.get("name_pinyin"), dynasty=p.get("dynasty"),
                   birth_date_id=born, death_date_id=died, status=p["status"],
                   identity_match=p["identity_match"], review_note=p.get("review_note"),
                   revision=p["revision"])
            for sid in p["source_ids"]:
                insert(self.db, "person_evidence", person_id=p["id"], citation_id=self.citation(sid))
            names = [("display", p["name"])]
            profile = p["author_profile"]
            if profile:
                insert(self.db, "author_profile", person_id=p["id"], biography=profile["biography"],
                       style_summary=profile["style_note"], style_method=profile["style_method"],
                       revision=p["revision"], status=p["status"],
                       proofreading_json=encode(p["proofreading"]))
                if profile.get("courtesy_name"):
                    names.append(("courtesy", profile["courtesy_name"]))
                if profile.get("art_name"):
                    names.extend(("art", name) for name in profile["art_name"].split("；"))
                # 陶潜在现有简介中明确记载；别名不是凭姓名模糊匹配推断。
                if p["id"] == "P10":
                    names.append(("alias", "陶潜"))
            for kind, name in names:
                sid = "SA06N" if p["id"] == "P06" and kind != "display" else p["source_ids"][0]
                insert(self.db, "person_name", id=stable_id("name", p["id"], kind, name),
                       person_id=p["id"], name=name, kind=kind, script="Hans",
                       citation_id=self.citation(sid))
            for i, fact in enumerate(p.get("fact_evidence", [])):
                for stance, sid_key, value_key in [
                    ("adopted", "source_id", "adopted"),
                    ("alternative", "alternative_source_id", "alternative"),
                ]:
                    insert(self.db, "person_fact_evidence", id=f"{p['id']}:fact:{i}:{stance}",
                           person_id=p["id"], field_key=fact["field"],
                           value_text=encode(fact[value_key]), citation_id=self.citation(fact[sid_key]),
                           stance=stance, editor_note=fact["note"])
            insert(self.db, "person_source_mapping", source_record_id=self.records["people.json"],
                   person_id=p["id"], mapping_status="imported_draft")
            insert(self.db, "person_external_id", person_id=p["id"], source_id=self.package_source,
                   external_id=p["id"], match_status=p["identity_match"],
                   review_note="保留已校读内容包稳定ID，不按姓名合并。")

    def works(self):
        for wid in self.work_ids:
            w = self.package[f"{wid}.json"]
            v = w["version"]
            composition = self.date(wid + ":composition", w["composition_date"])
            insert(self.db, "work", id=wid, display_title=w["title"], kind=w["kind"],
                   composition_date_id=composition, status=w["status"], revision=w["revision"])
            insert(self.db, "work_version", id=v["id"], work_id=wid, version_label=v.get("label", "首批校读稿"),
                   source_document_id=v["primary_source_id"], display_text=v["display_text"],
                   script=w["script"], transform_note=v["transform_note"], revision=w["revision"],
                   status=w["status"], review_status=v["review_status"])
            self.db.execute("UPDATE work SET preferred_version_id=? WHERE id=?", (v["id"], wid))
            review = w["proofreading"]
            insert(self.db, "work_review", work_version_id=v["id"], status=review["status"],
                   reviewer_kind=review["reviewer_kind"], reviewed_on=review["reviewed_on"],
                   scope_json=encode(review["scope"]), notes_json=encode(review["notes"]),
                   publication_status=review["publication_status"])
            for role, ids in [
                ("primary", [v["primary_source_id"]]),
                ("supporting", v["supporting_source_ids"]), ("proofreading", review["source_ids"]),
            ]:
                for sid in sorted(set(ids)):
                    insert(self.db, "work_version_source", work_version_id=v["id"],
                           source_document_id=sid, role=role, citation_id=self.citation(sid))
            for i, pid in enumerate(w["author_ids"]):
                insert(self.db, "work_authorship", work_id=wid, person_id=pid,
                       certainty="supported", citation_id=self.citation(v["primary_source_id"]),
                       display_order=i)
            for s in w["segments"]:
                insert(self.db, "segment", id=s["id"], work_version_id=s["version_id"],
                       parent_segment_id=s["parent_id"], kind=s["kind"], ordinal=s["ordinal"],
                       text=s["text"])
            for pronunciation in w["pronunciations"]:
                for t in pronunciation["tokens"]:
                    insert(self.db, "pronunciation",
                           id=f"{pronunciation['segment_id']}:py:{t['start']}",
                           segment_id=pronunciation["segment_id"], start_offset=t["start"],
                           end_offset=t["end"], character=t["char"], reading=t["reading"],
                           scheme=pronunciation["scheme"], method=pronunciation["method"],
                           status=pronunciation["status"])
            for t in w["teaching"]:
                insert(self.db, "teaching_content", id=t["id"], work_version_id=v["id"],
                       kind=t["kind"], term=t.get("term"), content=t["content"], method=t["method"],
                       revision=w["revision"], status=t["status"])
                for sid in t.get("source_ids", []):
                    insert(self.db, "teaching_evidence", teaching_content_id=t["id"],
                           citation_id=self.citation(sid),
                           note="背景事实参考；赏析为结合原文的AI综合解读，并非来源原话")
                for i, anchor in enumerate(t["anchors"]):
                    insert(self.db, "teaching_anchor", teaching_content_id=t["id"],
                           segment_id=anchor["segment_id"], work_version_id=v["id"],
                           start_offset=anchor["start"], end_offset=anchor["end"], sequence=i)
            form = w.get("form")
            if form:
                term_id = stable_id("form", form)
                self.db.execute(
                    """INSERT INTO taxonomy_term
                    (id,dimension,name,aliases,applicable_kinds,definition) VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                    (term_id, "form", form, FORM_ALIASES.get(form, ""), w["kind"], "本批编选体裁"),
                )
                insert(self.db, "work_term", work_id=wid, term_id=term_id,
                       origin="editorial", review_status="ai_reviewed")
            if w["tune"]:
                tid = stable_id("tune", w["tune"])
                self.db.execute("INSERT INTO tune_pattern(id,name,kind) VALUES (?,?,?) ON CONFLICT DO NOTHING",
                                (tid, w["tune"], "ci"))
                insert(self.db, "work_tune", work_id=wid, tune_pattern_id=tid,
                       citation_id=self.citation(v["primary_source_id"]))
            insert(self.db, "work_source_mapping", source_record_id=self.records[f"{wid}.json"],
                   work_id=wid, work_version_id=v["id"], mapping_status="imported_draft")
            insert(self.db, "revision_log", id=str(uuid.uuid4()), entity_table="work_version",
                   entity_id=v["id"], revision=w["revision"], action="import",
                   actor="importer", reason="经AI校读的离线草稿导入；未发布")
        for p in self.package["people.json"]["persons"]:
            if p["author_profile"]:
                for i, wid in enumerate(p["author_profile"]["representative_work_ids"]):
                    insert(self.db, "author_representative_work", person_id=p["id"], work_id=wid,
                           position=i)

    def events_and_relations(self):
        for key, (name, directed, inverse, category) in RELATIONS.items():
            insert(self.db, "relation_type", id=key, name=name, directed=directed,
                   inverse_label=inverse, category=category)
        for r in self.package["people.json"]["relations"]:
            insert(self.db, "person_relation", id=r["id"], from_person_id=r["from_person_id"],
                   to_person_id=r["to_person_id"], type_id=r["type"], directed=int(r["directed"]),
                   start_date_id=self.date(r["id"] + ":start", r["start_date"]),
                   end_date_id=self.date(r["id"] + ":end", r["end_date"]),
                   time_semantics=r["time_semantics"], certainty=r["certainty"], status=r["status"])
            for ev in r["evidence"]:
                insert(self.db, "relation_evidence", relation_id=r["id"],
                       citation_id=self.citation(ev["source_id"], ev["locator"]),
                       stance=ev["stance"], quoted_locator=ev["locator"])
        self.events()

    def events(self, events=None, places=None):
        for p in self.package["people.json"].get("places", []) if places is None else places:
            insert(self.db, "place", id=p["id"], historical_name=p["historical_name"],
                   modern_label=p.get("modern_label"), certainty=p["certainty"])
        for e in self.package["people.json"]["events"] if events is None else events:
            insert(self.db, "event", id=e["id"], kind="biographical", title=e["title"],
                   description=e.get("description"),
                   start_date_id=self.date(e["id"] + ":date", e["date"]),
                   time_semantics=e["time_semantics"], status=e["status"])
            for pid in e["person_ids"]:
                insert(self.db, "event_person", event_id=e["id"], person_id=pid)
            evidence = e.get("evidence") or [{"source_id": sid} for sid in e["source_ids"]]
            seen = set()
            for ev in evidence:
                cid = self.citation(ev["source_id"], ev.get("locator"))
                if cid not in seen:
                    insert(self.db, "event_evidence", event_id=e["id"], citation_id=cid,
                           stance=ev.get("stance", "supports"))
                    seen.add(cid)
            for place_id in e.get("place_ids", []):
                insert(self.db, "event_place", event_id=e["id"], place_id=place_id,
                       certainty="supported")
            # 旧包保留两条既有联动；新增事件显式声明作品。
            for wid in e.get("work_ids", {"E04": ["W09"], "E05": ["W14"]}.get(e["id"], [])):
                insert(self.db, "event_work", event_id=e["id"],
                       work_id=wid, certainty="supported")

    def run(self):
        self.sources_and_texts()
        self.persons()
        self.works()
        self.events_and_relations()


def import_package(path, directory: Path) -> dict:
    batch = str(uuid.uuid4())
    with connect(path) as db:
        check_schema(db)
        db.execute("""INSERT INTO source
            (id,name,source_kind,access_method,usage_note) VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING""",
            (PACKAGE_SOURCE, "首批20篇人工编选内容包", "editorial_package", "local_files",
             "AI整理与校读的未发布草稿；导入不是人工终审"))
        insert(db, "import_batch", id=batch, source_id=PACKAGE_SOURCE,
               source_revision=PACKAGE_REVISION, status="running")
        db.commit()
        records = {}
        try:
            raw = read_package(Path(directory))
            # 首先持久化原始输入；规范化失败仍保留批次和原始记录。
            db.begin_import()
            for name in PACKAGE_FILES:
                value = raw[name]
                sha = digest(value)
                rid = stable_id("record", PACKAGE_SOURCE, PACKAGE_REVISION, name, sha)
                previous = db.execute("SELECT id FROM source_record WHERE id=?", (rid,)).fetchone()
                if not previous:
                    insert(db, "source_record", id=rid, batch_id=batch, source_id=PACKAGE_SOURCE,
                           source_revision=PACKAGE_REVISION, record_key=name,
                           payload=value.decode("utf-8"), sha256=sha, byte_size=len(value),
                           parse_status="pending")
                records[name] = rid
                insert(db, "import_batch_record", batch_id=batch, source_record_id=rid,
                       action="reused" if previous else "captured")
            db.commit()
            package = validate_package(raw)
            fingerprint = digest(encode([(n, digest(raw[n])) for n in PACKAGE_FILES]).encode())
            db.begin_import()
            for rid in records.values():
                db.execute("UPDATE source_record SET parse_status='valid',error=NULL WHERE id=?", (rid,))
            current = db.execute("SELECT * FROM imported_package WHERE source_id=?",
                                 (PACKAGE_SOURCE,)).fetchone()
            if current and current["fingerprint"] == fingerprint:
                status = "reused"
                summary = {"status": status, "batch_id": batch, "records": len(records),
                           "canonical_rows_changed": 0}
            elif current:
                old = {r["record_key"]: r["id"] for r in db.execute(
                    """SELECT r.* FROM source_record r JOIN import_batch_record b ON b.source_record_id=r.id
                    WHERE b.batch_id=?""", (current["applied_batch_id"],))}
                changed = [name for name, rid in records.items() if old.get(name) != rid]
                for name in changed:
                    insert(db, "revision_candidate", id=str(uuid.uuid4()), batch_id=batch,
                           source_record_id=records[name], record_key=name,
                           reason="输入与已导入快照不同；保留现有内容、版本和审核状态，待显式合并")
                status = "candidate"
                summary = {"status": status, "batch_id": batch, "changed_files": changed,
                           "canonical_rows_changed": 0}
            else:
                Normalizer(db, package, records).run()
                # 在提交前验证实际写入行与输入内容，任何失败回滚本轮全部规范化写入。
                from .verification import verify_connection
                verification = verify_connection(db, package)
                insert(db, "imported_package", source_id=PACKAGE_SOURCE,
                       applied_batch_id=batch, fingerprint=fingerprint)
                status = "applied"
                summary = {"status": status, "batch_id": batch, "verification": verification}
            db.check_constraints()
            db.execute("""UPDATE import_batch SET status=?,summary=?,finished_at=CURRENT_TIMESTAMP
                          WHERE id=?""", (status, encode(summary), batch))
            db.commit()
            return summary
        except Exception as exc:
            db.rollback()
            db.execute("""UPDATE import_batch SET status='failed',error=?,finished_at=CURRENT_TIMESTAMP
                          WHERE id=?""", (f"{type(exc).__name__}: {exc}", batch))
            for rid in records.values():
                db.execute("""UPDATE source_record SET parse_status='failed',error=?
                    WHERE id=? AND parse_status='pending'""", (str(exc), rid))
            db.commit()
            raise


def candidate_batches(path) -> list[dict]:
    with connect(path, readonly=True) as db:
        return [dict(row) for row in db.execute(
            "SELECT id,status,started_at,finished_at,summary,error FROM import_batch ORDER BY started_at,id"
        )]
