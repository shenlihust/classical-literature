"""Create the textbook version of 闻王昌龄左迁龙标遥有此寄."""

import hashlib

from classical_literature.db import connect

WID = "SCH-b20ddf36194f2e654b65"
OLD = f"{WID}:v1"
NEW = f"{WID}:pep-2024-v2"
URL = "https://book.pep.com.cn/1311001101241/mobile/index.html"


def insert(db, table, row):
    cols = list(row)
    db.execute(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",
               tuple(row[k] for k in cols))


def main():
    with connect() as db:
        assert tuple(db.execute("SELECT current_database(),current_schema()").fetchone()) == (
            "classical_literature", "public"
        )
        db.begin_import()
        assert db.execute("SELECT preferred_version_id FROM work WHERE id=?", (WID,)).fetchone()[0] == OLD
        assert db.execute("SELECT count(*) FROM work_quote WHERE work_version_id=?", (OLD,)).fetchone()[0] == 0
        version = dict(db.execute("SELECT * FROM work_version WHERE id=?", (OLD,)).fetchone())
        assert version["display_text"].count("随风") == 1
        insert(db, "source_document", {"id": "pep:junior-7a-2024", "source_id": "pep:official",
               "title": "义务教育教科书语文七年级上册", "url": URL, "version": "封面标注2024",
               "capture_kind": "online_reader", "checked_on": "2026-10-29", "metadata_json": "{}"})
        insert(db, "citation", {"id": "pep:junior-7a-2024:p16", "source_document_id": "pep:junior-7a-2024",
               "locator": "第16页，古代诗歌四首", "retrieved_at": "2026-10-29"})
        version.update(id=NEW, version_label="人教社教材用字", source_document_id="pep:junior-7a-2024",
                       display_text=version["display_text"].replace("随风", "随君"), revision=2,
                       transform_note="依据人教社七年级上册第16页校对用字；原版本保留。仍待人工终审。")
        insert(db, "work_version", version)
        segments = [dict(x) for x in db.execute("SELECT * FROM segment WHERE work_version_id=? ORDER BY CASE WHEN parent_segment_id IS NULL THEN 0 ELSE 1 END,ordinal", (OLD,))]
        mapping = {s["id"]: f"{s['id']}:pep2024" for s in segments}
        target = None
        for s in segments:
            old_id = s["id"]
            if s["kind"] == "sentence" and "随风" in s["text"]:
                target = (mapping[old_id], s["text"].index("随风"))
            s.update(id=mapping[old_id], work_version_id=NEW, parent_segment_id=mapping.get(s["parent_segment_id"]),
                     text=s["text"].replace("随风", "随君"))
            insert(db, "segment", s)
            insert(db, "text_revision_mapping", {"old_segment_id": old_id, "new_segment_id": s["id"],
                   "mapping_status": "mapped", "review_note": "教材异文等长替换。"})
        assert target
        for p in db.execute("SELECT p.* FROM pronunciation p JOIN segment s ON s.id=p.segment_id WHERE s.work_version_id=?", (OLD,)).fetchall():
            row = dict(p)
            row.update(id=f"{row['id']}:pep2024", segment_id=mapping[row["segment_id"]])
            if row["segment_id"] == target[0] and row["start_offset"] == target[1] + 1:
                assert row["character"] == "风"
                row.update(character="君", reading="jūn")
            insert(db, "pronunciation", row)
        for item in db.execute("SELECT * FROM teaching_content WHERE work_version_id=?", (OLD,)).fetchall():
            row = dict(item)
            old_item = row["id"]
            row.update(id=f"{old_item}:pep2024", work_version_id=NEW)
            if row["kind"] == "translation":
                row["content"] = row["content"].replace("愿它随风陪伴你", "愿它伴随你")
            insert(db, "teaching_content", row)
            for ev in db.execute("SELECT * FROM teaching_evidence WHERE teaching_content_id=?", (old_item,)).fetchall():
                evidence = dict(ev)
                evidence["teaching_content_id"] = row["id"]
                insert(db, "teaching_evidence", evidence)
            for a in db.execute("SELECT * FROM teaching_anchor WHERE teaching_content_id=?", (old_item,)).fetchall():
                anchor = dict(a)
                anchor.update(teaching_content_id=row["id"], work_version_id=NEW, segment_id=mapping[anchor["segment_id"]])
                insert(db, "teaching_anchor", anchor)
        note = f"{WID}:pep2024:variant"
        insert(db, "teaching_content", {"id": note, "work_version_id": NEW, "kind": "annotation", "term": "随君",
               "content": "教材作“随君直到夜郎西”，另有“随风直到夜郎西”的写法。本库保留此前版本。",
               "method": "editorial_source_comparison", "revision": 1, "status": "published"})
        insert(db, "teaching_anchor", {"teaching_content_id": note, "work_version_id": NEW, "segment_id": target[0],
               "start_offset": target[1], "end_offset": target[1]+2, "sequence": 0})
        insert(db, "teaching_evidence", {"teaching_content_id": note, "citation_id": "pep:junior-7a-2024:p16", "note": "教材用字依据"})
        insert(db, "work_version_source", {"work_version_id": NEW, "source_document_id": "pep:junior-7a-2024",
               "role": "primary", "citation_id": "pep:junior-7a-2024:p16", "editorial_note": "第16页教材用字"})
        db.execute("UPDATE work SET preferred_version_id=?,revision=revision+1 WHERE id=? AND preferred_version_id=?", (NEW, WID, OLD))
        volume = "pep-junior-7a-2024"
        title = "闻王昌龄左迁龙标遥有此寄"
        section = "第一单元·第4课·古代诗歌四首"
        page = "16"
        ident = "tw-" + hashlib.sha256("|".join([volume, WID, title, section, page]).encode()).hexdigest()[:24]
        insert(db, "textbook_work", {"id": ident, "textbook_volume_id": volume, "work_id": WID,
               "work_version_id": NEW, "textbook_title": title, "section_name": section, "printed_page": page,
               "selection_note": "教材作“随君直到夜郎西”，另有“随风”异文。", "start_offset": 0,
               "end_offset": 33, "review_status": "published", "checked_on": "2026-10-29"})
        db.check_constraints()
        db.commit()
    print("教材版本、异文和教材关联已写入")


if __name__ == "__main__":
    main()
