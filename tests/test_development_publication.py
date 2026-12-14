from classical_literature.db import PROJECT_ROOT, connect
from classical_literature.development_publication import apply_development_publication
from classical_literature.importer import import_package, insert
from classical_literature.repository import Catalog


def test_publish_existing_and_new_content_without_faking_review(loaded_db):
    with connect(loaded_db, readonly=True) as db:
        database, schema = tuple(db.execute('SELECT current_database(),current_schema()').fetchone())
        reviews = [tuple(r) for r in db.execute('SELECT work_version_id,reviewer_kind,status FROM work_review ORDER BY work_version_id')]
        assert Catalog(db).works()['total'] == 0
    result = apply_development_publication(loaded_db, database=database, schema=schema, dry_run=True)
    assert result['updated']['work'] == 20
    with connect(loaded_db, readonly=True) as db:
        assert Catalog(db).works()['total'] == 0
    result = apply_development_publication(loaded_db, database=database, schema=schema)
    assert result['updated']['work'] == 20
    with connect(loaded_db) as db:
        assert Catalog(db).works()['total'] == 20
        assert [tuple(r) for r in db.execute('SELECT work_version_id,reviewer_kind,status FROM work_review ORDER BY work_version_id')] == reviews
        insert(db, 'person', id='auto-person', display_name='测试作者', dynasty='唐', status='draft',
               identity_match='editorial_identity', revision=1)
        assert db.execute("SELECT status FROM person WHERE id='auto-person'").fetchone()[0] == 'published'
        db.commit()


def test_new_import_is_visible_without_preview(empty_db):
    with connect(empty_db) as db:
        db.execute('UPDATE content_settings SET auto_publish=TRUE WHERE id=1')
        db.commit()
    import_package(empty_db, PROJECT_ROOT / 'data/samples/v1')
    with connect(empty_db, readonly=True) as db:
        assert Catalog(db).works()['total'] == 20
        assert db.execute("SELECT count(*) FROM work WHERE status='draft'").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM work_review WHERE reviewer_kind='human'").fetchone()[0] == 0
