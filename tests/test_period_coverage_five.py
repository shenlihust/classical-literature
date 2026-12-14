import json

from classical_literature import period_coverage_five as batch
from classical_literature.db import connect
from classical_literature.importer import digest, insert
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, snapshot


def test_adds_full_text_and_preserves_existing_excerpt(loaded_db):
    data = json.loads(batch.FILE.read_text())
    old = json.loads((batch.PROJECT_ROOT / 'data/editorial/remaining-priority-two/curated.json').read_text())
    excerpt = next(w for w in old['works'] if w['title'] == '哀江南赋·节选')
    with connect(loaded_db) as db:
        for row in data['works']:
            name = row['author']
            insert(db, 'person', id='person:' + name, display_name=name, dynasty=row['dynasty'], status='draft',
                   identity_match='editorial_identity', revision=1)
            insert(db, 'person_name', id='name:' + name, person_id='person:' + name, name=name, kind='display', script='Hans')
            insert(db, 'author_profile', person_id='person:' + name, biography=name, style_summary='待核',
                   style_method='ai_original_summary', status='draft', revision=1)
        source = db.execute('SELECT id FROM source_document LIMIT 1').fetchone()[0]
        insert(db, 'work', id=batch.EXCERPT, display_title=excerpt['title'], kind='prose', status='draft', revision=1)
        insert(db, 'work_version', id=batch.EXCERPT + ':v1', work_id=batch.EXCERPT, version_label='节选',
               source_document_id=source, display_text='\n'.join(excerpt['body']), script='Hans', transform_note='测试',
               revision=1, status='draft', review_status='ai_reviewed')
        db.execute('UPDATE work SET preferred_version_id=? WHERE id=?', (batch.EXCERPT + ':v1', batch.EXCERPT))
        insert(db, 'work_authorship', work_id=batch.EXCERPT, person_id='person:庾信', role='author',
               certainty='supported', display_order=0)
        db.commit()
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
    dry = batch.import_period_five(loaded_db, dry_run=True)
    assert (dry['added_works'], dry['added_authors']) == (5, 0)
    assert dry['decisions'][0]['existing_excerpt_verified']
    with connect(loaded_db, readonly=True) as db:
        assert snapshot(db) == before
    result = batch.import_period_five(loaded_db)
    assert result['added_works'] == 5 and batch.import_period_five(loaded_db)['status'] == 'reused'
    rows = {w['title']: w for w in data['works']}
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        assert db.execute('SELECT display_text FROM work_version WHERE id=?', (batch.EXCERPT + ':v1',)).fetchone()[0] == '\n'.join(excerpt['body'])
        preview, public = Catalog(db, preview=True), Catalog(db)
        for decision in result['decisions']:
            work = preview.work(decision['work_id'])
            row = rows[decision['title']]
            assert work['status'] == 'draft' and work['authors'][0]['display_name'] == row['author']
            assert digest(work['display_text'].encode()) == row['source']['body_sha256']
            assert public.work(decision['work_id']) is None
