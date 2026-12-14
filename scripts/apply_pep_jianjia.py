"""Create a source-aligned 蒹葭 version while preserving the earlier text."""

import hashlib

from apply_pep_suijun import insert

from classical_literature.db import connect

WID = "SCH-a572c7d5653f6dc16c8e"
OLD = f"{WID}:v1"
NEW = f"{WID}:pep-2024-v2"
CHANGED = f"{WID}:p6:s1"


def main():
    with connect() as db:
        assert tuple(db.execute("SELECT current_database(),current_schema()").fetchone()) == (
            "classical_literature", "public"
        )
        db.begin_import()
        assert db.execute("SELECT preferred_version_id FROM work WHERE id=?", (WID,)).fetchone()[0] == OLD
        assert db.execute("SELECT count(*) FROM work_quote WHERE work_version_id=?", (OLD,)).fetchone()[0] == 0
        version = dict(db.execute("SELECT * FROM work_version WHERE id=?", (OLD,)).fetchone())
        assert version["display_text"].count("蒹所谓伊人") == 1
        insert(db, "source_document", {"id": "pep:junior-8b-2024", "source_id": "pep:official",
               "title": "义务教育教科书语文八年级下册",
               "url": "https://book.pep.com.cn/1311001202251/mobile/index.html", "version": "封面标注2024",
               "capture_kind": "online_reader", "checked_on": "2026-10-29", "metadata_json": "{}"})
        insert(db, "citation", {"id": "pep:junior-8b-2024:p72", "source_document_id": "pep:junior-8b-2024",
               "locator": "第72页，《诗经》二首", "retrieved_at": "2026-10-29"})
        version.update(id=NEW, version_label="人教社教材用字", source_document_id="pep:junior-8b-2024",
                       display_text=version["display_text"].replace("蒹所谓伊人", "所谓伊人"), revision=2,
                       transform_note="依据人教社教材删除第六段疑似衍字；原版本保留。仍待人工终审。")
        insert(db, "work_version", version)
        segments = [dict(x) for x in db.execute("SELECT * FROM segment WHERE work_version_id=? ORDER BY CASE WHEN parent_segment_id IS NULL THEN 0 ELSE 1 END,ordinal", (OLD,))]
        mapping = {s["id"]: f"{s['id']}:pep2024" for s in segments}
        for s in segments:
            old_id = s["id"]
            s.update(id=mapping[old_id], work_version_id=NEW, parent_segment_id=mapping.get(s["parent_segment_id"]),
                     text=s["text"].replace("蒹所谓伊人", "所谓伊人"))
            insert(db, "segment", s)
            insert(db, "text_revision_mapping", {"old_segment_id": old_id, "new_segment_id": s["id"],
                   "mapping_status": "mapped", "review_note": "教材版本第六段删除疑似衍字并重新定位。"})
        for p in db.execute("SELECT p.* FROM pronunciation p JOIN segment s ON s.id=p.segment_id WHERE s.work_version_id=?", (OLD,)).fetchall():
            row = dict(p)
            old_segment = row["segment_id"]
            if old_segment == CHANGED and row["start_offset"] == 0:
                assert row["character"] == "蒹"
                continue
            if old_segment == CHANGED:
                row["start_offset"] -= 1
                row["end_offset"] -= 1
            row.update(id=f"{row['id']}:pep2024", segment_id=mapping[old_segment])
            insert(db, "pronunciation", row)
        for item in db.execute("SELECT * FROM teaching_content WHERE work_version_id=?", (OLD,)).fetchall():
            row = dict(item)
            old_item = row["id"]
            row.update(id=f"{old_item}:pep2024", work_version_id=NEW)
            if row["term"] == "蒹葭":
                row["content"] = "芦苇一类的水边植物；读jiān jiā。"
            if row["kind"] == "background":
                row["content"] = "《蒹葭》收入《诗经》，作者未详。诗以秋日水岸为场景，反复描写对‘伊人’的寻求。"
            if row["kind"] == "translation":
                row["content"] = row["content"].replace("（本段开头的“蒹”字无法与后文连成通常句义，疑为衍字。）", "")
            insert(db, "teaching_content", row)
            for ev in db.execute("SELECT * FROM teaching_evidence WHERE teaching_content_id=?", (old_item,)).fetchall():
                evidence = dict(ev)
                evidence["teaching_content_id"] = row["id"]
                insert(db, "teaching_evidence", evidence)
            for a in db.execute("SELECT * FROM teaching_anchor WHERE teaching_content_id=?", (old_item,)).fetchall():
                anchor = dict(a)
                old_segment = anchor["segment_id"]
                if old_segment == CHANGED:
                    anchor["start_offset"] = max(0, anchor["start_offset"] - 1)
                    anchor["end_offset"] -= 1
                anchor.update(teaching_content_id=row["id"], work_version_id=NEW, segment_id=mapping[old_segment])
                insert(db, "teaching_anchor", anchor)
        note = f"{WID}:pep2024:variant"
        insert(db, "teaching_content", {"id": note, "work_version_id": NEW, "kind": "annotation", "term": "所谓伊人",
               "content": "教材此句作“所谓伊人，在水之湄”。本库此前版本句首多一“蒹”字，疑为衍字；原版本保留。",
               "method": "editorial_source_comparison", "revision": 1, "status": "published"})
        insert(db, "teaching_anchor", {"teaching_content_id": note, "work_version_id": NEW,
               "segment_id": mapping[CHANGED], "start_offset": 0, "end_offset": 4, "sequence": 0})
        insert(db, "teaching_evidence", {"teaching_content_id": note, "citation_id": "pep:junior-8b-2024:p72", "note": "教材用字依据"})
        insert(db, "work_version_source", {"work_version_id": NEW, "source_document_id": "pep:junior-8b-2024",
               "role": "primary", "citation_id": "pep:junior-8b-2024:p72", "editorial_note": "第72页教材用字"})
        db.execute("UPDATE work SET preferred_version_id=?,revision=revision+1 WHERE id=? AND preferred_version_id=?", (NEW, WID, OLD))
        volume, title, section, page = "pep-junior-8b-2024", "蒹葭", "第三单元·第12课·《诗经》二首", "72"
        ident = "tw-" + hashlib.sha256("|".join([volume, WID, title, section, page]).encode()).hexdigest()[:24]
        insert(db, "textbook_work", {"id": ident, "textbook_volume_id": volume, "work_id": WID,
               "work_version_id": NEW, "textbook_title": title, "section_name": section, "printed_page": page,
               "selection_note": "教材第二章作“所谓伊人，在水之湄”；原库版本句首疑多一字。",
               "start_offset": 0, "end_offset": len(version["display_text"]), "review_status": "published", "checked_on": "2026-10-29"})
        bad_pinyin = db.execute("SELECT count(*) FROM pronunciation p JOIN segment s ON s.id=p.segment_id WHERE s.work_version_id=? AND substring(s.text from p.start_offset+1 for 1)<>p.character", (NEW,)).fetchone()[0]
        bad_anchors = db.execute("SELECT count(*) FROM teaching_anchor a JOIN segment s ON s.id=a.segment_id WHERE a.work_version_id=? AND a.end_offset>length(s.text)", (NEW,)).fetchone()[0]
        assert bad_pinyin == bad_anchors == 0
        db.check_constraints()
        db.commit()
    print("教材版本、原库疑似衍字说明和教材关联已写入")


if __name__ == "__main__":
    main()
