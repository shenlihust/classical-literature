import copy
import json

import pytest

from classical_literature import song_existing_priority as batch
from classical_literature.db import connect
from classical_literature.importer import digest, insert
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, snapshot


def test_batch_appends_drafts_and_marks_disputed_attribution(empty_db):
    data = json.loads(batch.FILE.read_text())
    with connect(empty_db) as db:
        for name in sorted({w['author'] for w in data['works']}):
            insert(db, 'person', id=name, display_name=name, dynasty='北宋', status='draft',
                   identity_match='editorial_identity', revision=1)
            insert(db, 'person_name', id='name:' + name, person_id=name, name=name, kind='display', script='Hans')
            insert(db, 'author_profile', person_id=name, biography=name, style_summary='待核',
                   style_method='ai_original_summary', status='draft', revision=1)
        db.commit()
    with connect(empty_db, readonly=True) as db:
        before = snapshot(db)
    assert batch.import_song_existing(empty_db, dry_run=True)['added_works'] == 25
    with connect(empty_db, readonly=True) as db:
        assert snapshot(db) == before
    result = batch.import_song_existing(empty_db)
    assert (result['added_authors'], result['added_works']) == (0, 25)
    assert batch.import_song_existing(empty_db)['status'] == 'reused'
    with connect(empty_db, readonly=True) as db:
        assert_preserved(db, before)
        preview, public = Catalog(db, preview=True), Catalog(db)
        rows = {w['title']: w for w in data['works']}
        for item in result['decisions']:
            row = rows[item['title']]
            work = preview.work(item['work_id'])
            assert work['status'] == 'draft'
            assert [a['display_name'] for a in work['authors']] == [row['author']]
            assert digest(work['display_text'].encode()) == row['source']['body_sha256']
            assert public.work(item['work_id']) is None
            certainty = db.execute('SELECT certainty FROM work_authorship WHERE work_id=?', (item['work_id'],)).fetchone()[0]
            assert certainty == ('disputed' if row['entry_no'] in {20, 28} else 'supported')
            if row['entry_no'] in {20, 28}:
                assert len(work['sources']) >= 2


def test_scope_preface_and_attribution_guards():
    data = json.loads(batch.FILE.read_text())
    assert len(data['works']) == 25 and not data['people']
    by_id = {w['entry_no']: w for w in data['works']}
    assert by_id[126]['body'][0] == '（登采石蛾眉亭）'
    assert by_id[28]['body'][-1].endswith('依依梦里无寻处。')
    assert any('悠悠梦里' in v for v in by_id[28]['source']['variants'])
    changed = copy.deepcopy(data)
    changed['works'][0]['source']['revision'] = 1
    with pytest.raises(ValueError, match='Source revision mismatch'):
        batch.preflight(None, changed)
    changed = copy.deepcopy(data)
    changed['works'][0]['authorship_certainty'] = 'supported'
    with pytest.raises(ValueError, match='Attribution dispute not recorded'):
        batch.preflight(None, changed)
