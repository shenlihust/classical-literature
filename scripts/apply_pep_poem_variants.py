"""Publish two textbook-aligned immutable versions and preserve earlier variants."""

from classical_literature.db import connect

BOOK_URL = "https://book.pep.com.cn/1211001301241/mobile/index.html"
ITEMS = (
    ("SCH-ef3a9e4f0a1a1e61d23e", "白云深处", "白云生处", "深", "生", "shēng"),
    ("SCH-17b3766d8c9ea089805c", "山水色", "山水翠", "色", "翠", "cuì"),
)


def insert(db, table, row):
    columns = list(row)
    db.execute(
        f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
        tuple(row[column] for column in columns),
    )


def main():
    with connect() as db:
        assert tuple(db.execute("SELECT current_database(),current_schema()").fetchone()) == (
            "classical_literature", "public"
        )
        db.begin_import()
        insert(db, "source", {
            "id": "pep:official", "name": "人民教育出版社", "base_url": "https://jc.pep.com.cn/",
            "source_kind": "publisher", "access_method": "online_reader",
            "usage_note": "以电子教材核对篇目及异文", "checked_at": "2026-10-29",
        })
        insert(db, "source_document", {
            "id": "pep:primary-3a-2024", "source_id": "pep:official",
            "title": "义务教育教科书语文三年级上册", "url": BOOK_URL,
            "version": "封面标注2024", "capture_kind": "online_reader",
            "checked_on": "2026-10-29", "metadata_json": "{}",
        })
        insert(db, "citation", {
            "id": "pep:primary-3a-2024:p14", "source_document_id": "pep:primary-3a-2024",
            "locator": "第14页，古诗三首", "retrieved_at": "2026-10-29",
        })
        for wid, old_phrase, new_phrase, old_char, new_char, reading in ITEMS:
            work = dict(db.execute("SELECT * FROM work WHERE id=?", (wid,)).fetchone())
            old_id = work["preferred_version_id"]
            old = dict(db.execute("SELECT * FROM work_version WHERE id=?", (old_id,)).fetchone())
            new_id = f"{wid}:pep-2024-v2"
            assert old_id == f"{wid}:v1" and old["display_text"].count(old_phrase) == 1
            version = dict(old)
            version.update(id=new_id, version_label="人教社教材用字", revision=old["revision"] + 1,
                           source_document_id="pep:primary-3a-2024",
                           display_text=old["display_text"].replace(old_phrase, new_phrase),
                           transform_note="依据人教社三年级上册第14页校对用字；原版本保留。仍待人工终审。")
            insert(db, "work_version", version)
            segments = [dict(x) for x in db.execute(
                "SELECT * FROM segment WHERE work_version_id=? ORDER BY CASE WHEN parent_segment_id IS NULL THEN 0 ELSE 1 END,ordinal", (old_id,))]
            segment_ids = {s["id"]: f"{s['id']}:pep2024" for s in segments}
            target_sentence = None
            for segment in segments:
                original_id = segment["id"]
                if segment["kind"] == "sentence" and old_phrase in segment["text"]:
                    target_sentence = (segment_ids[original_id], segment["text"].index(old_phrase))
                segment.update(id=segment_ids[original_id], work_version_id=new_id,
                               parent_segment_id=segment_ids.get(segment["parent_segment_id"]),
                               text=segment["text"].replace(old_phrase, new_phrase))
                insert(db, "segment", segment)
                insert(db, "text_revision_mapping", {"old_segment_id": original_id,
                       "new_segment_id": segment["id"], "mapping_status": "mapped",
                       "review_note": "教材版本：等长异文替换，偏移保持不变。"})
            assert target_sentence
            for r in db.execute("SELECT p.* FROM pronunciation p JOIN segment s ON s.id=p.segment_id WHERE s.work_version_id=?", (old_id,)).fetchall():
                row = dict(r)
                old_segment = row["segment_id"]
                row.update(id=f"{row['id']}:pep2024", segment_id=segment_ids[old_segment])
                if row["segment_id"] == target_sentence[0] and row["character"] == old_char:
                    row.update(character=new_char, reading=reading)
                insert(db, "pronunciation", row)
            teaching = [dict(x) for x in db.execute("SELECT * FROM teaching_content WHERE work_version_id=?", (old_id,))]
            teaching_ids = {t["id"]: f"{t['id']}:pep2024" for t in teaching}
            for row in teaching:
                old_teaching = row["id"]
                row.update(id=teaching_ids[old_teaching], work_version_id=new_id)
                if wid == ITEMS[0][0] and row["kind"] == "background":
                    row["content"] = "诗写秋日山行。本版本按人教社教材作“白云生处”，另有“白云深处”的写法。"
                if wid == ITEMS[0][0] and row["kind"] == "translation":
                    row["content"] = row["content"].replace("白云深处还有人家", "白云升起的地方还有人家")
                insert(db, "teaching_content", row)
                for evidence in db.execute("SELECT * FROM teaching_evidence WHERE teaching_content_id=?", (old_teaching,)).fetchall():
                    ev = dict(evidence)
                    ev["teaching_content_id"] = row["id"]
                    insert(db, "teaching_evidence", ev)
                for anchor in db.execute("SELECT * FROM teaching_anchor WHERE teaching_content_id=?", (old_teaching,)).fetchall():
                    a = dict(anchor)
                    a.update(teaching_content_id=row["id"], work_version_id=new_id,
                             segment_id=segment_ids[a["segment_id"]])
                    insert(db, "teaching_anchor", a)
            annotation_id = f"{wid}:pep2024:variant"
            insert(db, "teaching_content", {"id": annotation_id, "work_version_id": new_id,
                   "kind": "annotation", "term": new_phrase,
                   "content": f"教材作“{new_phrase}”，另有“{old_phrase}”的写法。本库保留此前版本。",
                   "method": "editorial_source_comparison", "revision": 1, "status": "published"})
            insert(db, "teaching_anchor", {"teaching_content_id": annotation_id, "work_version_id": new_id,
                   "segment_id": target_sentence[0], "start_offset": target_sentence[1],
                   "end_offset": target_sentence[1] + len(new_phrase), "sequence": 0})
            insert(db, "teaching_evidence", {"teaching_content_id": annotation_id,
                   "citation_id": "pep:primary-3a-2024:p14", "note": "教材用字依据"})
            insert(db, "work_version_source", {"work_version_id": new_id,
                   "source_document_id": "pep:primary-3a-2024", "role": "primary",
                   "citation_id": "pep:primary-3a-2024:p14", "editorial_note": "第14页教材用字"})
            db.execute("UPDATE work SET preferred_version_id=?,revision=revision+1 WHERE id=? AND preferred_version_id=?", (new_id, wid, old_id))
            db.execute("UPDATE textbook_work SET work_version_id=?,selection_note=? WHERE work_id=? AND work_version_id=? AND textbook_volume_id=?",
                       (new_id, f"教材用字为“{new_phrase}”；另有“{old_phrase}”异文。", wid, old_id, "pep-primary-3a-2024"))
            assert db.execute("SELECT preferred_version_id FROM work WHERE id=?", (wid,)).fetchone()[0] == new_id
            assert db.execute("SELECT count(*) FROM textbook_work WHERE work_id=? AND work_version_id=?", (wid, new_id)).fetchone()[0] == 1
        db.check_constraints()
        db.commit()
    print("已发布 2 个教材版本，保留原版本并关联异文注释。")


if __name__ == "__main__":
    main()
