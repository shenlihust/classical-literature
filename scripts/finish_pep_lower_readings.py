"""Complete pronunciation and variant notes for the corrected textbook versions."""

from apply_pep_path_variants import insert
from pypinyin import Style, lazy_pinyin

from classical_literature.db import connect

MISSING = (
    "SCH-f74c56ef436c5c5cd80f:p3:s1:pep-lower",
    "SCH-f1d6157a62e7d0a29e95:pep-lower:preface:s1",
    "SCH-396bd673113d9c5c2649:pep-lower:preface:s1",
)
NOTES = (
    ("SCH-f74c56ef436c5c5cd80f", "p1:s1", "辩斗", "教材作‘辩斗’，本库原版本作‘辩日’。", "pep:primary-6b-2019:repair:81"),
    ("SCH-54c63a34af6e7eb25937", "p9:s1", "遍", "教材作‘遍’，也有写作‘徧’的版本；原版本曾将通假提示误放在正文中。", "pep:junior-9b-2018:repair:124–125"),
)


def main():
    with connect() as db:
        assert tuple(db.execute("SELECT current_database(),current_schema()").fetchone()) == ("classical_literature", "public")
        db.begin_import()
        for sid in MISSING:
            text = db.execute("SELECT text FROM segment WHERE id=?", (sid,)).fetchone()[0]
            readings = lazy_pinyin(text, style=Style.TONE, errors=lambda s: list(s))
            assert len(readings) == len(text)
            existing = {row[0] for row in db.execute("SELECT start_offset FROM pronunciation WHERE segment_id=?", (sid,))}
            for i, char in enumerate(text):
                if "\u3400" <= char <= "\u9fff" and i not in existing:
                    insert(db, "pronunciation", dict(id=f"{sid}:added-pinyin:{i}", segment_id=sid, start_offset=i, end_offset=i+1,
                           character=char, reading=readings[i], scheme="pinyin_tone_mark", method="dictionary_context_draft",
                           note="新增教材正文自动注音，待人工校核。", status="published"))
        for wid, suffix, term, content, citation in NOTES:
            vid, sid, ident = f"{wid}:pep-lower-v2", f"{wid}:{suffix}:pep-lower", f"{wid}:pep-lower:variant"
            if db.execute("SELECT 1 FROM teaching_content WHERE id=?", (ident,)).fetchone():
                continue
            text = db.execute("SELECT text FROM segment WHERE id=?", (sid,)).fetchone()[0]
            start = text.index(term)
            insert(db, "teaching_content", dict(id=ident, work_version_id=vid, kind="annotation", term=term, content=content,
                   method="editorial_source_comparison", revision=1, status="published"))
            insert(db, "teaching_anchor", dict(teaching_content_id=ident, work_version_id=vid, segment_id=sid,
                   start_offset=start, end_offset=start+len(term), sequence=0))
            insert(db, "teaching_evidence", dict(teaching_content_id=ident, citation_id=citation, note="教材用字依据"))
        db.check_constraints()
        db.commit()
    print("已补齐新增正文注音和异文说明")


if __name__ == "__main__":
    main()
