"""Restore textbook punctuation for 观书有感（其二） in a new immutable version."""

import hashlib

from apply_pep_path_variants import insert

from classical_literature.db import connect

WID = "SCH-c0cd838c6eefb3d11fc2"
OLD, NEW = f"{WID}:v1", f"{WID}:pep-2024-v2"
SOURCE = "pep:primary-6a-2024"
URL = "https://book.pep.com.cn/1211001601261/mobile/index.html"


def position(i):
    return i + i // 7 + (1 if i >= 14 else 0)


def end_position(i):
    return position(i - 1) + 1


def punctuate(value):
    assert len(value) == 28
    return value[:7] + "，" + value[7:14] + "。\n" + value[14:21] + "，" + value[21:] + "。"


def main():
    with connect() as db:
        assert tuple(db.execute("SELECT current_database(),current_schema()").fetchone()) == ("classical_literature", "public")
        db.begin_import()
        assert db.execute("SELECT preferred_version_id FROM work WHERE id=?", (WID,)).fetchone()[0] == OLD
        assert db.execute("SELECT count(*) FROM work_quote WHERE work_version_id=?", (OLD,)).fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM textbook_work WHERE work_id=?", (WID,)).fetchone()[0] == 0
        if not db.execute("SELECT 1 FROM source_document WHERE id=?", (SOURCE,)).fetchone():
            insert(db, "source_document", {"id": SOURCE, "source_id": "pep:official", "title": "义务教育教科书语文六年级上册",
                   "url": URL, "version": "封面标注2024", "capture_kind": "online_reader", "checked_on": "2026-10-29", "metadata_json": "{}"})
        citation = f"{SOURCE}:p48"
        insert(db, "citation", {"id": citation, "source_document_id": SOURCE, "locator": "第48页，日积月累", "retrieved_at": "2026-10-29"})
        version = dict(db.execute("SELECT * FROM work_version WHERE id=?", (OLD,)).fetchone())
        assert version["display_text"] == "昨夜江边春水生蒙冲巨舰一毛轻向来枉费推移力此日中流自在行"
        version.update(id=NEW, version_label="人教社教材用字及标点", source_document_id=SOURCE,
                       display_text=punctuate(version["display_text"]), revision=2,
                       transform_note="据人教社六年级上册第48页补标点；保留原版本，仍待人工终审。")
        insert(db, "work_version", version)
        segments = [dict(s) for s in db.execute("SELECT * FROM segment WHERE work_version_id=? ORDER BY CASE WHEN parent_segment_id IS NULL THEN 0 ELSE 1 END,ordinal", (OLD,))]
        mapping = {s["id"]: f"{s['id']}:pep2024" for s in segments}
        for s in segments:
            prior = s["id"]
            s.update(id=mapping[prior], work_version_id=NEW, parent_segment_id=mapping.get(s["parent_segment_id"]))
            if s["kind"] != "title":
                s["text"] = punctuate(s["text"])
            insert(db, "segment", s)
            insert(db, "text_revision_mapping", {"old_segment_id": prior, "new_segment_id": s["id"], "mapping_status": "mapped", "review_note": "补教材标点，锚点按码点映射。"})
        for p in db.execute("SELECT p.* FROM pronunciation p JOIN segment s ON s.id=p.segment_id WHERE s.work_version_id=?", (OLD,)).fetchall():
            row = dict(p)
            if row["segment_id"].endswith(":s1"):
                row["start_offset"], row["end_offset"] = position(row["start_offset"]), end_position(row["end_offset"])
            row.update(id=f"{row['id']}:pep2024", segment_id=mapping[row["segment_id"]])
            insert(db, "pronunciation", row)
        for content in db.execute("SELECT * FROM teaching_content WHERE work_version_id=?", (OLD,)).fetchall():
            row = dict(content)
            prior = row["id"]
            row.update(id=f"{prior}:pep2024", work_version_id=NEW)
            insert(db, "teaching_content", row)
            for evidence in db.execute("SELECT * FROM teaching_evidence WHERE teaching_content_id=?", (prior,)).fetchall():
                evidence = dict(evidence)
                evidence["teaching_content_id"] = row["id"]
                insert(db, "teaching_evidence", evidence)
            for anchor in db.execute("SELECT * FROM teaching_anchor WHERE teaching_content_id=?", (prior,)).fetchall():
                anchor = dict(anchor)
                anchor.update(teaching_content_id=row["id"], work_version_id=NEW, segment_id=mapping[anchor["segment_id"]],
                              start_offset=position(anchor["start_offset"]), end_offset=end_position(anchor["end_offset"]))
                insert(db, "teaching_anchor", anchor)
        note = f"{WID}:pep2024:variant"
        insert(db, "teaching_content", {"id": note, "work_version_id": NEW, "kind": "annotation", "term": "蒙冲",
               "content": "教材作“蒙冲”，也有“艨艟”的写法。", "method": "editorial_source_comparison", "revision": 1, "status": "published"})
        insert(db, "teaching_anchor", {"teaching_content_id": note, "work_version_id": NEW, "segment_id": mapping[f"{WID}:p1:s1"],
               "start_offset": position(7), "end_offset": end_position(9), "sequence": 0})
        insert(db, "teaching_evidence", {"teaching_content_id": note, "citation_id": citation, "note": "教材用字依据"})
        insert(db, "work_version_source", {"work_version_id": NEW, "source_document_id": SOURCE, "role": "primary", "citation_id": citation, "editorial_note": "第48页"})
        db.execute("UPDATE work SET preferred_version_id=?,revision=revision+1 WHERE id=? AND preferred_version_id=?", (NEW, WID, OLD))
        volume, title, section, page = "pep-primary-6a-2024", "观书有感（其二）", "日积月累", "48"
        ident = "tw-" + hashlib.sha256("|".join((volume, WID, title, section, page)).encode()).hexdigest()[:24]
        insert(db, "textbook_work", {"id": ident, "textbook_volume_id": volume, "work_id": WID, "work_version_id": NEW,
               "textbook_title": title, "section_name": section, "printed_page": page,
               "selection_note": "教材作“蒙冲”，另有“艨艟”写法；补教材标点。", "start_offset": 0,
               "end_offset": len(version["display_text"]), "review_status": "published", "checked_on": "2026-10-29"})
        db.check_constraints()
        db.commit()
        print("已创建教材版本并关联，长度", len(version["display_text"]))


if __name__ == "__main__":
    main()
