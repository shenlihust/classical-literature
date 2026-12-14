import copy
import json

import pytest

from classical_literature import deferred_priority, remaining_priority
from classical_literature.db import connect
from classical_literature.importer import digest
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, snapshot


def test_deferred_batch_is_additive_draft_and_idempotent(loaded_db):
    assert remaining_priority.import_remaining(loaded_db)['status'] == 'applied'
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
    dry = deferred_priority.import_deferred(loaded_db, dry_run=True)
    assert (dry['added_authors'], dry['added_works']) == (8, 8)
    with connect(loaded_db, readonly=True) as db:
        assert snapshot(db) == before
    result = deferred_priority.import_deferred(loaded_db)
    assert (result['added_authors'], result['added_works']) == (8, 8)
    assert deferred_priority.import_deferred(loaded_db)['status'] == 'reused'
    data = json.loads(deferred_priority.FILE.read_text())
    works = {w['title']: w for w in data['works']}
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        preview, published = Catalog(db, preview=True), Catalog(db)
        for decision in result['decisions']:
            row = works[decision['title']]
            work = preview.work(decision['work_id'])
            assert work['status'] == 'draft'
            assert [a['display_name'] for a in work['authors']] == [row['author']]
            assert digest(work['display_text'].encode()) == row['source']['body_sha256']
            assert published.work(decision['work_id']) is None
        assert preview.authors('王士祯')[0]['display_name'] == '王士禛'
        assert preview.authors('雎景臣')[0]['display_name'] == '睢景臣'


def test_deferred_boundaries_and_attribution_guard():
    data = json.loads(deferred_priority.FILE.read_text())
    works = {w['author']: w for w in data['works']}
    assert len(works['睢景臣']['body']) == 8
    assert works['睢景臣']['body'][-1].startswith('（尾）')
    assert '身沉心不改' in ''.join(works['顾炎武']['body'])
    assert '破钵无人识' in ''.join(works['苏曼殊']['body'])
    assert '乌舍凌波' not in ''.join(works['苏曼殊']['body'])
    assert ''.join(works['朱彝尊']['body']).endswith('各自寒')
    altered = copy.deepcopy(data)
    altered['works'][0]['source']['source_header'] = '作者：其他人'
    with pytest.raises(ValueError, match='attribution requires review'):
        deferred_priority.preflight(None, altered)
