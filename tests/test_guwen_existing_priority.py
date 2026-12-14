import copy
import json

import pytest

from classical_literature import guwen_existing_priority as batch
from classical_literature.db import connect
from classical_literature.importer import digest, insert
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, snapshot


def test_batch_adds_drafts_preserving_existing_rows(empty_db):
    data = json.loads(batch.FILE.read_text())
    with connect(empty_db) as db:
        for name in ('司马迁', '刘基'):
            insert(db, 'person', id=name, display_name=name, dynasty='西汉' if name == '司马迁' else '明',
                   status='draft', identity_match='editorial_identity', revision=1)
            insert(db, 'person_name', id='name:' + name, person_id=name, name=name, kind='display', script='Hans')
            insert(db, 'author_profile', person_id=name, biography=name, style_summary='待核',
                   style_method='ai_original_summary', status='draft', revision=1)
        db.commit()
    with connect(empty_db, readonly=True) as db:
        before = snapshot(db)
    assert batch.import_guwen_existing(empty_db, dry_run=True)['added_works'] == 14
    with connect(empty_db, readonly=True) as db:
        assert snapshot(db) == before
    result = batch.import_guwen_existing(empty_db)
    assert (result['added_authors'], result['added_works']) == (0, 14)
    assert batch.import_guwen_existing(empty_db)['status'] == 'reused'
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
            assert public.work(item['work_id']) is None and len(work['sources']) >= 3
            certainty = db.execute('SELECT certainty FROM work_authorship WHERE work_id=?', (item['work_id'],)).fetchone()[0]
            assert certainty == ('traditional_attribution' if row['author'] == '司马迁' else 'supported')


def test_fixed_scope_and_damaged_source_guard():
    data = json.loads(batch.FILE.read_text())
    assert len(data['works']) == 14 and not data['people']
    rows = {w['entry_no']: w for w in data['works']}
    assert rows[76]['title'] == '秦楚之际月表序'
    assert rows[77]['title'] == '高祖功臣侯年表序'
    assert rows[87]['title'].endswith('选文')
    assert rows[207]['author'] == '刘基'
    assert rows[207]['source']['page'] == '郁離子/東陵侯'
    assert '閟极则达' in ''.join(rows[207]['body']) and '壅极则通' in ''.join(rows[207]['body'])
    altered = copy.deepcopy(data)
    altered['works'][-1]['body'][0] = altered['works'][-1]['body'][0].replace('閟极则达', '极则达')
    with pytest.raises(ValueError, match='Incomplete underlying text'):
        batch.preflight(None, altered)
    altered = copy.deepcopy(data)
    altered['works'][0]['source']['revision'] = 1
    with pytest.raises(ValueError, match='Unpinned source'):
        batch.preflight(None, altered)
