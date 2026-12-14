"""回读关系表，校验内容完整性；不从原始JSON层直接返回页面数据。"""
from __future__ import annotations

import hashlib
import json

from .db import check_schema, connect
from .validation import WORK_IDS, is_han, read_package, require, validate_package

COUNT_TABLES = (
    "work", "work_version", "segment", "pronunciation", "teaching_content",
    "teaching_anchor", "person", "author_profile", "event", "person_relation",
    "source_document", "source_text", "media_asset",
)


def verify_connection(db, package=None):
    db.check_constraints()
    has_settings = db.execute("SELECT to_regclass('content_settings')").fetchone()[0] is not None
    auto_publish = has_settings and db.execute('SELECT auto_publish FROM content_settings WHERE id=1').fetchone()[0]

    def expected_status(value):
        return 'published' if auto_publish and value in ('draft', 'reviewing') else value

    require(not db.execute("""SELECT conname FROM pg_constraint
        WHERE connamespace=current_schema()::regnamespace AND NOT convalidated""").fetchall(),
        "存在未验证的数据库约束")
    counts = {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
              for table in COUNT_TABLES}
    require(counts["work"] == 20 and counts["work_version"] == 20, "作品或版本数量错误")
    require(counts["author_profile"] == 10 and counts["person"] == 11, "人物数量错误")
    require(counts["person_relation"] == 6, "关系数量错误")
    if package:
        require(counts["event"] == len(package["people.json"]["events"]), "事件数量错误")
    require(counts["media_asset"] == 0, "测试媒体不应进入内容库")
    require({r[0] for r in db.execute("SELECT id FROM work")} == set(WORK_IDS), "作品集合不完整")
    body_chars = title_chars = sentences = paragraphs = 0
    for work in db.execute("SELECT * FROM work ORDER BY id").fetchall():
        version = db.execute("SELECT * FROM work_version WHERE id=?",
                             (work["preferred_version_id"],)).fetchone()
        require(version is not None and version["work_id"] == work["id"], "首选版本错配")
        segments = [dict(s) for s in db.execute(
            "SELECT * FROM segment WHERE work_version_id=? ORDER BY ordinal,id", (version["id"],)
        )]
        roots = sorted([s for s in segments if not s["parent_segment_id"] and s["kind"] != "title"],
                       key=lambda s: s["ordinal"])
        require("\n".join(s["text"] for s in roots) == version["display_text"], "正文重组失败")
        titles = [s for s in segments if s["kind"] == "title"]
        require(len(titles) == 1 and titles[0]["text"] == work["display_title"], "标题片段错误")
        for root in roots:
            children = sorted([s for s in segments if s["parent_segment_id"] == root["id"]],
                              key=lambda s: s["ordinal"])
            require("".join(s["text"] for s in children) == root["text"], "句段重组失败")
        paragraphs += len(roots)
        for s in segments:
            if s["kind"] not in ("title", "sentence"):
                continue
            tokens = db.execute("""SELECT start_offset,end_offset,character,reading
                FROM pronunciation WHERE segment_id=? ORDER BY start_offset""", (s["id"],)).fetchall()
            expected = [(i, i + 1, c) for i, c in enumerate(s["text"]) if is_han(c)]
            require([tuple(t)[:3] for t in tokens] == expected, f"{s['id']}拼音码点不完整")
            require(all(t["reading"] for t in tokens), "读音为空")
            if s["kind"] == "title":
                title_chars += len(tokens)
            else:
                body_chars += len(tokens)
                sentences += 1
        translated = {r[0] for r in db.execute("""SELECT a.segment_id FROM teaching_anchor a
            JOIN teaching_content t ON t.id=a.teaching_content_id
            JOIN segment s ON s.id=a.segment_id
            WHERE t.work_version_id=? AND t.kind='translation'
              AND a.start_offset=0 AND a.end_offset=length(s.text)""", (version["id"],))}
        require(translated == {s["id"] for s in segments if s["kind"] == "sentence"}, "译文覆盖不全")
        if package:
            w = package[f"{work['id']}.json"]
            require(work["display_title"] == w["title"] and work["status"] == expected_status(w["status"]), "作品元信息不一致")
            require(version["display_text"] == w["version"]["display_text"], "原文与输入不一致")
            require(version["transform_note"] == w["version"]["transform_note"], "校订记录丢失")
            expected_segments = {
                (s["id"], s["version_id"], s["parent_id"], s["kind"], s["ordinal"], s["text"])
                for s in w["segments"]
            }
            require(expected_segments == {
                (s["id"], s["work_version_id"], s["parent_segment_id"], s["kind"], s["ordinal"], s["text"])
                for s in segments
            }, "片段与输入不一致")
            for p in w["pronunciations"]:
                actual = [dict(t) for t in db.execute("""SELECT start_offset AS start,end_offset AS end,
                    character AS char,reading FROM pronunciation WHERE segment_id=? ORDER BY start_offset""",
                    (p["segment_id"],))]
                require(actual == p["tokens"], "拼音与输入不一致")
            for t in w["teaching"]:
                row = db.execute("SELECT * FROM teaching_content WHERE id=?", (t["id"],)).fetchone()
                require(row is not None and all(row[k] == t.get(k) for k in
                        ("kind", "term", "content", "method")) and row['status'] == expected_status(t['status']), "译注与输入不一致")
                anchors = [dict(a) for a in db.execute("""SELECT segment_id,start_offset AS start,
                    end_offset AS end FROM teaching_anchor WHERE teaching_content_id=? ORDER BY sequence""",
                    (t["id"],))]
                require(anchors == t["anchors"], "教学锚点与输入不一致")
                evidence = {r[0] for r in db.execute("""SELECT c.source_document_id
                    FROM teaching_evidence e JOIN citation c ON c.id=e.citation_id
                    WHERE e.teaching_content_id=?""", (t["id"],))}
                require(evidence == set(t.get("source_ids", [])), "教学参考来源丢失")
    if package:
        people = package["people.json"]
        for p in people["persons"]:
            person = db.execute("SELECT * FROM person WHERE id=?", (p["id"],)).fetchone()
            require(person["display_name"] == p["name"] and person["status"] == expected_status(p["status"]), "人物元数据错误")
            evidence = {r[0] for r in db.execute("""SELECT c.source_document_id
                FROM person_evidence e JOIN citation c ON c.id=e.citation_id
                WHERE e.person_id=?""", (p["id"],))}
            require(evidence == set(p["source_ids"]), "人物参考来源丢失")
            for field in ("birth", "death"):
                date = db.execute("SELECT * FROM historical_date WHERE id=?",
                                  (person[field + "_date_id"],)).fetchone()
                expected = p[field]
                require((date is None) == (expected is None), "未知日期丢失")
                if expected:
                    require(date["year_min"] == expected["year_min"]
                            and date["year_max"] == expected["year_max"]
                            and date["month"] is None and date["day"] is None, "日期范围或精度错误")
            if p["author_profile"]:
                ap = db.execute("SELECT * FROM author_profile WHERE person_id=?", (p["id"],)).fetchone()
                require(ap["biography"] == p["author_profile"]["biography"]
                        and ap["style_summary"] == p["author_profile"]["style_note"], "作者简介丢失")
                represented = {r[0] for r in db.execute(
                    "SELECT work_id FROM author_representative_work WHERE person_id=?", (p["id"],))}
                require(represented == set(p["author_profile"]["representative_work_ids"]), "代表作关联错误")
            expected_facts = {(f["field"], stance, json.dumps(f[key], ensure_ascii=False, sort_keys=True,
                              separators=(",", ":")))
                             for f in p.get("fact_evidence", [])
                             for stance, key in (("adopted", "adopted"), ("alternative", "alternative"))}
            require(expected_facts == {tuple(row) for row in db.execute(
                "SELECT field_key,stance,value_text FROM person_fact_evidence WHERE person_id=?", (p["id"],)
            )}, "年代异说丢失")
        for e in people["events"]:
            row = db.execute("""SELECT e.*,d.year_min,d.year_max FROM event e
                                JOIN historical_date d ON d.id=e.start_date_id WHERE e.id=?""", (e["id"],)).fetchone()
            require(row is not None and row["title"] == e["title"]
                    and row["year_min"] == e["date"]["year_min"]
                    and row["year_max"] == e["date"]["year_max"]
                    and row["description"] == e.get("description")
                    and row["status"] == expected_status(e["status"]), "事件元数据丢失")
            require({r[0] for r in db.execute("SELECT person_id FROM event_person WHERE event_id=?",
                                           (e["id"],))} == set(e["person_ids"]), "事件参与者丢失")
            require({r[0] for r in db.execute("SELECT place_id FROM event_place WHERE event_id=?",
                                            (e["id"],))} == set(e.get("place_ids", [])), "事件地点丢失")
            expected_works = e.get("work_ids", {"E04": ["W09"], "E05": ["W14"]}.get(e["id"], []))
            require({r[0] for r in db.execute("SELECT work_id FROM event_work WHERE event_id=?",
                                            (e["id"],))} == set(expected_works), "事件作品联动丢失")
            sources = {s["id"]: s for s in package["sources.json"]["sources"]}
            evidence = e.get("evidence") or [{"source_id": sid} for sid in e["source_ids"]]
            expected = {(ev["source_id"], ev.get("locator") or sources[ev["source_id"]]["locator"],
                         ev.get("stance", "supports")) for ev in evidence}
            actual = {tuple(r) for r in db.execute("""SELECT c.source_document_id,c.locator,ee.stance
                FROM event_evidence ee JOIN citation c ON c.id=ee.citation_id WHERE ee.event_id=?""", (e["id"],))}
            require(actual == expected, "事件出处丢失")
        for p in people.get("places", []):
            row = db.execute("SELECT * FROM place WHERE id=?", (p["id"],)).fetchone()
            require(row is not None and row["historical_name"] == p["historical_name"]
                    and row["modern_label"] == p.get("modern_label") and row["latitude"] is None
                    and row["longitude"] is None and row["certainty"] == p["certainty"], "地点元数据错配")
        for r in people["relations"]:
            row = db.execute("SELECT * FROM person_relation WHERE id=?", (r["id"],)).fetchone()
            require(row["from_person_id"] == r["from_person_id"]
                    and row["to_person_id"] == r["to_person_id"] and row["type_id"] == r["type"],
                    "人物关系错配")
            actual = {(e["source_document_id"], e["locator"], e["stance"]) for e in db.execute(
                """SELECT c.source_document_id,c.locator,e.stance FROM relation_evidence e
                JOIN citation c ON c.id=e.citation_id WHERE e.relation_id=?""", (r["id"],))}
            require(actual == {(e["source_id"], e["locator"], e["stance"]) for e in r["evidence"]},
                    "关系证据丢失")
        for r in package["source-texts.private.json"]["records"]:
            row = db.execute("SELECT * FROM source_text WHERE source_document_id=?",
                             (r["source_id"],)).fetchone()
            require(row["original_text"] == r["text"]
                    and row["source_html_sha256"] == r.get("source_html_sha256"), "底本摘录或真实哈希不一致")
        for s in package["sources.json"]["sources"]:
            row = db.execute("SELECT * FROM source_document WHERE id=?", (s["id"],)).fetchone()
            require(row["url"] == s["url"] and row["version"] == s.get("version"), "来源版本错配")
        require(counts["teaching_content"] == sum(len(package[f"{w}.json"]["teaching"]) for w in WORK_IDS),
                "教学内容数量错误")
    for r in db.execute("SELECT payload,sha256,byte_size FROM source_record"):
        value = r["payload"].encode("utf-8")
        require(hashlib.sha256(value).hexdigest() == r["sha256"] and len(value) == r["byte_size"],
                "原始输入哈希不一致")
    require((body_chars, title_chars, paragraphs, sentences) == (4328, 84, 85, 267), "内容覆盖统计不一致")
    return {"result": "PASS", **counts, "body_han_pinyin_pairs": body_chars,
            "title_han_pinyin_pairs": title_chars, "paragraphs": paragraphs, "sentences": sentences,
            "foreign_key_check": "PASS", "content_integrity_check": "PASS", "database": "PostgreSQL"}


def verify_database(path, directory=None):
    package = validate_package(read_package(directory)) if directory else None
    with connect(path, readonly=True) as db:
        check_schema(db)
        return verify_connection(db, package)
