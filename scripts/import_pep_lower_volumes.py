"""Import individually verified PEP lower-term textbook associations."""

import csv
import hashlib
from pathlib import Path

from pep_textbook_scope import LOWER_VOLUMES as VOLUMES
from pep_textbook_scope import is_standalone

from classical_literature.db import connect

TSV = Path("data/editorial/school-expansion/pep-verified-2026-10-29.tsv")


def main():
    with TSV.open(encoding="utf-8", newline="") as source:
        rows = [row for row in csv.DictReader(source, delimiter="\t") if row["volume_id"] in VOLUMES
                and is_standalone(row["volume_id"], row["work_id"], row["section_name"], row["printed_page"])]
    with connect() as db:
        assert tuple(db.execute("SELECT current_database(),current_schema()").fetchone()) == (
            "classical_literature", "public"
        )
        db.begin_import()
        for row in rows:
            assert row["review_status"] == "published" and row["stage"] in {"primary", "junior"}
            db.execute("""INSERT INTO textbook_volume
                (id,publisher,subject,stage,grade,volume,edition_note,source_url,checked_on)
                VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                (row["volume_id"], "人民教育出版社", "语文", row["stage"], int(row["grade"]),
                 row["volume"], row["edition_note"], row["source_url"], "2026-10-29"))
            volume = db.execute("SELECT grade,volume,source_url FROM textbook_volume WHERE id=?", (row["volume_id"],)).fetchone()
            assert tuple(volume) == (int(row["grade"]), row["volume"], row["source_url"])
            work = db.execute("""SELECT w.status,w.preferred_version_id,v.status AS version_status,v.display_text
                FROM work w JOIN work_version v ON v.id=w.preferred_version_id WHERE w.id=?""", (row["work_id"],)).fetchone()
            assert work and work["status"] == work["version_status"] == "published"
            assert work["preferred_version_id"] == row["work_version_id"]
            start, end = int(row["start_offset"]), int(row["end_offset"])
            assert 0 <= start < end <= len(work["display_text"])
            existing = db.execute("""SELECT id FROM textbook_work WHERE textbook_volume_id=? AND work_id=?
                AND textbook_title=? AND section_name=? AND printed_page=?""",
                (row["volume_id"], row["work_id"], row["textbook_title"], row["section_name"], row["printed_page"])).fetchone()
            key = "|".join(row[k] for k in ("volume_id", "work_id", "textbook_title", "section_name", "printed_page"))
            ident = existing[0] if existing else "tw-" + hashlib.sha256(key.encode()).hexdigest()[:24]
            db.execute("""INSERT INTO textbook_work
                (id,textbook_volume_id,work_id,work_version_id,textbook_title,section_name,printed_page,
                 selection_note,start_offset,end_offset,review_status,checked_on)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                (ident, row["volume_id"], row["work_id"], row["work_version_id"], row["textbook_title"],
                 row["section_name"], row["printed_page"], row["selection_note"], start, end, "published", "2026-10-29"))
            saved = db.execute("SELECT work_version_id,start_offset,end_offset FROM textbook_work WHERE id=?", (ident,)).fetchone()
            assert tuple(saved) == (row["work_version_id"], start, end)
        db.check_constraints()
        db.commit()
    print(f"已核对 {len(rows)} 条四册教材关联。")


if __name__ == "__main__":
    main()
