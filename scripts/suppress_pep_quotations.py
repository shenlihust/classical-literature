"""Withdraw quotation-only associations from the checked textbooks.

Rows and immutable text versions remain available for editorial audit.
"""

from pep_textbook_scope import VOLUMES, is_standalone

from classical_literature.db import connect


def main():
    with connect() as db:
        assert tuple(db.execute("SELECT current_database(), current_schema()").fetchone()) == ("classical_literature", "public")
        db.begin_import()
        rows = db.execute("""SELECT id,textbook_volume_id,work_id,section_name,printed_page
                             FROM textbook_work WHERE review_status='published'""").fetchall()
        excluded = [r for r in rows if r["textbook_volume_id"] in VOLUMES and not is_standalone(
            r["textbook_volume_id"], r["work_id"], r["section_name"], r["printed_page"])]
        for row in excluded:
            db.execute("UPDATE textbook_work SET review_status='draft' WHERE id=?", (row["id"],))
        # Include previously suppressed associations so the operation is resumable.
        excerpt_ids = {r[0] for r in db.execute("""SELECT DISTINCT work_id FROM textbook_work
            WHERE work_id LIKE 'pep-excerpt:%' AND textbook_volume_id IN (?,?,?,?,?)""", tuple(sorted(VOLUMES)))}
        hidden = 0
        for work_id in excerpt_ids:
            other = db.execute("SELECT 1 FROM textbook_work WHERE work_id=? AND review_status='published' LIMIT 1", (work_id,)).fetchone()
            if not other:
                changed = db.execute("UPDATE work SET status='withdrawn' WHERE id=? AND status='published' RETURNING id", (work_id,)).fetchone()
                hidden += int(bool(changed))
        db.check_constraints()
        db.commit()
    print(f"撤下教材关联 {len(excluded)} 条；隐藏仅为引句建立的作品 {hidden} 篇。")


if __name__ == "__main__":
    main()
