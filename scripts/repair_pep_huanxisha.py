"""Align the six-lower textbook reading 萧萧 and preserve the earlier version."""

from apply_pep_path_variants import insert

from classical_literature.db import connect

WID = "SCH-f1d6157a62e7d0a29e95"
OLD, NEW = f"{WID}:pep-lower-v2", f"{WID}:pep-lower-v3"
CITATION = "pep:primary-6b-2019:repair:119"


def main():
    with connect() as db:
        assert tuple(db.execute("SELECT current_database(),current_schema()").fetchone()) == ("classical_literature", "public")
        db.begin_import()
        assert db.execute("SELECT preferred_version_id FROM work WHERE id=?", (WID,)).fetchone()[0] == OLD
        assert db.execute("SELECT count(*) FROM work_quote WHERE work_version_id=?", (OLD,)).fetchone()[0] == 0
        version = dict(db.execute("SELECT * FROM work_version WHERE id=?", (OLD,)).fetchone())
        assert version["display_text"].count("潇潇") == 1
        version.update(id=NEW, display_text=version["display_text"].replace("潇潇", "萧萧"), revision=3,
                       transform_note="依据六年级下册第119页补小序并校正‘萧萧’；原版本及‘潇潇’异文保留，待人工终审。")
        insert(db, "work_version", version)
        segments = [dict(s) for s in db.execute("SELECT * FROM segment WHERE work_version_id=? ORDER BY CASE WHEN parent_segment_id IS NULL THEN 0 ELSE 1 END,ordinal", (OLD,))]
        mapping = {s["id"]: s["id"] + ":v3" for s in segments}
        target = None
        for s in segments:
            prior = s["id"]
            if s["kind"] == "sentence" and "潇潇" in s["text"]:
                target = (mapping[prior], s["text"].index("潇潇"))
            s.update(id=mapping[prior], work_version_id=NEW, parent_segment_id=mapping.get(s["parent_segment_id"]), text=s["text"].replace("潇潇", "萧萧"))
            insert(db, "segment", s)
            insert(db, "text_revision_mapping", dict(old_segment_id=prior, new_segment_id=s["id"], mapping_status="mapped", review_note="教材作萧萧，等长替换。"))
        assert target
        for p in db.execute("SELECT p.* FROM pronunciation p JOIN segment s ON s.id=p.segment_id WHERE s.work_version_id=?", (OLD,)).fetchall():
            p = dict(p)
            p.update(id=p["id"]+":v3", segment_id=mapping[p["segment_id"]])
            if p["segment_id"] == target[0] and target[1] <= p["start_offset"] < target[1]+2:
                assert p["character"] == "潇"
                p.update(character="萧", reading="xiāo")
            insert(db, "pronunciation", p)
        for item in db.execute("SELECT * FROM teaching_content WHERE work_version_id=?", (OLD,)).fetchall():
            item = dict(item)
            prior = item["id"]
            item.update(id=prior+":v3", work_version_id=NEW,
                        term=item["term"].replace("潇潇", "萧萧") if item["term"] else None,
                        content=item["content"].replace("潇潇", "萧萧"))
            insert(db, "teaching_content", item)
            for e in db.execute("SELECT * FROM teaching_evidence WHERE teaching_content_id=?", (prior,)).fetchall():
                e = dict(e)
                e["teaching_content_id"] = item["id"]
                insert(db, "teaching_evidence", e)
            for a in db.execute("SELECT * FROM teaching_anchor WHERE teaching_content_id=?", (prior,)).fetchall():
                a = dict(a)
                a.update(teaching_content_id=item["id"], work_version_id=NEW, segment_id=mapping[a["segment_id"]])
                insert(db, "teaching_anchor", a)
        note = f"{WID}:pep-lower-v3:variant"
        insert(db, "teaching_content", dict(id=note, work_version_id=NEW, kind="annotation", term="萧萧",
               content="人教社教材作‘萧萧’，也有‘潇潇’的写法；本库保留此前版本。", method="editorial_source_comparison", revision=1, status="published"))
        insert(db, "teaching_anchor", dict(teaching_content_id=note, work_version_id=NEW, segment_id=target[0], start_offset=target[1], end_offset=target[1]+2, sequence=0))
        insert(db, "teaching_evidence", dict(teaching_content_id=note, citation_id=CITATION, note="教材用字依据"))
        insert(db, "work_version_source", dict(work_version_id=NEW, source_document_id="pep:primary-6b-2019", role="primary", citation_id=CITATION, editorial_note="小序与教材用字"))
        db.execute("UPDATE work SET preferred_version_id=?,revision=revision+1 WHERE id=? AND preferred_version_id=?", (NEW, WID, OLD))
        db.execute("UPDATE textbook_work SET work_version_id=?,selection_note=? WHERE work_id=? AND work_version_id=?", (NEW, "教材含小序，正文作‘萧萧’，另有‘潇潇’异文。", WID, OLD))
        assert db.execute("SELECT count(*) FROM pronunciation p JOIN segment s ON p.segment_id=s.id WHERE s.work_version_id=? AND substring(s.text from p.start_offset+1 for 1)<>p.character", (NEW,)).fetchone()[0] == 0
        db.check_constraints()
        db.commit()
    print("已校正教材异文并保留旧版本")


if __name__ == "__main__":
    main()
