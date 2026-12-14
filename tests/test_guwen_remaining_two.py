import copy
import json

import pytest

from classical_literature import guwen_remaining_two as batch
from classical_literature.db import connect
from classical_literature.importer import digest, insert
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, snapshot


def test_same_title_different_text_is_kept_and_drafts_are_private(loaded_db):
    with connect(loaded_db) as db:
        source = db.execute('SELECT id FROM source_document LIMIT 1').fetchone()[0]
        insert(db, 'work', id='left-test', display_title='郑伯克段于鄢', kind='prose', status='draft', revision=1)
        insert(db, 'work_version', id='left-test:v1', work_id='left-test', version_label='左传',
               source_document_id=source, display_text='初，郑武公娶于申，曰武姜。生庄公及共叔段。',
               script='Hans', transform_note='测试', revision=1, status='draft', review_status='ai_reviewed')
        db.execute("UPDATE work SET preferred_version_id='left-test:v1' WHERE id='left-test'")
        db.commit()
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
        old = db.execute("SELECT display_text FROM work_version WHERE id='left-test:v1'").fetchone()[0]
    dry = batch.import_guwen_two(loaded_db, dry_run=True)
    assert (dry['added_works'], dry['added_authors']) == (2, 0)
    with connect(loaded_db, readonly=True) as db:
        assert snapshot(db) == before
    result = batch.import_guwen_two(loaded_db)
    assert (result['added_works'], result['added_authors']) == (2, 0)
    assert batch.import_guwen_two(loaded_db)['status'] == 'reused'
    data = json.loads(batch.FILE.read_text())
    rows = {r['title']: r for r in data['works']}
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        assert db.execute("SELECT display_text FROM work_version WHERE id='left-test:v1'").fetchone()[0] == old
        preview, public = Catalog(db, preview=True), Catalog(db)
        for decision in result['decisions']:
            work = preview.work(decision['work_id'])
            assert work['status'] == 'draft' and not work['authors']
            assert digest(work['display_text'].encode()) == rows[decision['title']]['source']['body_sha256']
            assert len(work['sources']) >= 2 and public.work(decision['work_id']) is None
            assert db.execute('SELECT count(*) FROM work_authorship WHERE work_id=?', (decision['work_id'],)).fetchone()[0] == 0


def test_rejects_edited_text_and_person_attribution():
    data = json.loads(batch.FILE.read_text())
    altered = copy.deepcopy(data)
    altered['works'][0]['body'][0] += '字'
    with pytest.raises(ValueError, match='Text checksum mismatch'):
        batch.preflight(None, altered)
    altered = copy.deepcopy(data)
    altered['works'][1]['collective'] = False
    with pytest.raises(ValueError, match='Unexpected attribution'):
        batch.preflight(None, altered)
