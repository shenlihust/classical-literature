import pytest
from sqlalchemy.exc import IntegrityError

from classical_literature.db import connect
from classical_literature.repository import Catalog


def test_textbook_grade_and_work_version_constraints(loaded_db):
    with connect(loaded_db) as db:
        work = db.execute('SELECT id,preferred_version_id FROM work ORDER BY id LIMIT 1').fetchone()
        db.execute("""INSERT INTO textbook_volume
            (id,publisher,subject,stage,grade,volume,edition_note,source_url,checked_on)
            VALUES ('v1','出版社','语文','junior',9,'下册','审定2018','https://example.org/book','2026-10-29')""")
        db.execute("""INSERT INTO textbook_work
            (id,textbook_volume_id,work_id,work_version_id,textbook_title,section_name,printed_page,
             selection_note,start_offset,end_offset,review_status,checked_on)
            VALUES ('m1','v1',?,?, '作品','课文','1','节选',0,1,'published','2026-10-29')""", tuple(work))
        assert db.execute('SELECT grade FROM textbook_volume WHERE id=?', ('v1',)).fetchone()[0] == 9
        db.commit()

    with connect(loaded_db, readonly=True) as db:
        work_detail = Catalog(db, preview=True).work(work[0])
        assert len(work_detail['textbooks']) == 1
        assert work_detail['textbooks'][0]['grade'] == 9
        assert work_detail['textbooks'][0]['volume'] == '下册'
        assert work_detail['textbooks'][0]['edition_note'] == '审定2018'
        catalog = Catalog(db, preview=True)
        assert [book['id'] for book in catalog.filters()['textbooks']] == ['v1']
        assert [book['id'] for book in catalog.filters(kind='ci')['textbooks']] == ['v1']
        assert [item['id'] for item in catalog.works(textbook='v1')['items']] == [work[0]]
        assert [item['id'] for item in catalog.works(textbook='grade:9:下册')['items']] == [work[0]]
        assert catalog.works(textbook='grade:8:下册')['total'] == 0
        assert catalog.works(textbook='unknown')['total'] == 0

    with connect(loaded_db) as db:
        db.execute("UPDATE textbook_work SET review_status='draft' WHERE id='m1'")
        db.commit()
    with connect(loaded_db, readonly=True) as db:
        assert Catalog(db, preview=True).work(work[0])['textbooks'] == []
        assert Catalog(db, preview=True).filters()['textbooks'] == []
        assert Catalog(db, preview=True).works(textbook='v1')['total'] == 0

    with connect(loaded_db) as db, pytest.raises(IntegrityError):
        db.execute("""INSERT INTO textbook_volume
            (id,publisher,subject,stage,grade,volume,edition_note,source_url,checked_on)
            VALUES ('v2','出版社','语文','junior',NULL,'下册','版次','https://example.org/book','2026-10-29')""")

    with connect(loaded_db) as db, pytest.raises(IntegrityError):
        db.execute("""INSERT INTO textbook_work
            (id,textbook_volume_id,work_id,work_version_id,textbook_title,section_name,printed_page,
             selection_note,start_offset,end_offset,review_status,checked_on)
            VALUES ('m2','v1',?,?, '作品','课文','2','节选',3,2,'published','2026-10-29')""", tuple(work))


def test_grade_volume_combines_versions_without_duplicate_works(loaded_db):
    with connect(loaded_db) as db:
        works = db.execute('SELECT id,preferred_version_id FROM work ORDER BY id LIMIT 2').fetchall()
        for volume_id, grade in [('old', 9), ('new', 9), ('other', 8)]:
            db.execute("""INSERT INTO textbook_volume
                (id,publisher,subject,stage,grade,volume,edition_note,source_url,checked_on)
                VALUES (?,'出版社','语文','junior',?,'下册','版次','https://example.org/book','2026-10-29')""",
                (volume_id, grade))
        for entry, volume_id, work in [('one', 'old', works[0]), ('two', 'new', works[0]),
                                       ('three', 'new', works[1]), ('four', 'other', works[1])]:
            db.execute("""INSERT INTO textbook_work
                (id,textbook_volume_id,work_id,work_version_id,textbook_title,section_name,printed_page,
                 selection_note,review_status,checked_on)
                VALUES (?,?,?,?,'作品','课文','1','选文','published','2026-10-29')""",
                (entry, volume_id, *tuple(work)))
        db.commit()
    with connect(loaded_db, readonly=True) as db:
        catalog = Catalog(db, preview=True)
        assert {item['id'] for item in catalog.works(textbook='grade:9:下册')['items']} == {w[0] for w in works}
        assert catalog.works(textbook='grade:9:下册')['total'] == 2
        assert catalog.works(textbook='grade:8:下册')['total'] == 1
