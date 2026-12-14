import copy
import json

import pytest

from classical_literature import guwen_collective_priority as batch
from classical_literature.db import connect
from classical_literature.importer import digest
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, snapshot


def test_collective_passages_are_drafts_without_person_authors(empty_db):
    data = json.loads(batch.FILE.read_text())
    with connect(empty_db, readonly=True) as db:
        before = snapshot(db)
    assert batch.import_guwen_collective(empty_db, dry_run=True)['added_works'] == 20
    with connect(empty_db, readonly=True) as db:
        assert snapshot(db) == before
    result = batch.import_guwen_collective(empty_db)
    assert (result['added_authors'], result['added_works']) == (0, 20)
    assert batch.import_guwen_collective(empty_db)['status'] == 'reused'
    with connect(empty_db, readonly=True) as db:
        assert_preserved(db, before)
        assert db.execute('SELECT count(*) FROM person').fetchone()[0] == 0
        preview, public = Catalog(db, preview=True), Catalog(db)
        rows = {w['title']: w for w in data['works']}
        for item in result['decisions']:
            row = rows[item['title']]
            work = preview.work(item['work_id'])
            assert work['status'] == 'draft' and work['authors'] == []
            assert digest(work['display_text'].encode()) == row['source']['body_sha256']
            assert public.work(item['work_id']) is None and len(work['sources']) >= 2
            assert db.execute('SELECT count(*) FROM work_authorship WHERE work_id=?', (item['work_id'],)).fetchone()[0] == 0


def test_rejects_altered_text_or_individual_attribution():
    data = json.loads(batch.FILE.read_text())
    altered = copy.deepcopy(data)
    altered['works'][0]['body'][0] += '字'
    with pytest.raises(ValueError, match='Text checksum mismatch'):
        batch.preflight(None, altered)
    altered = copy.deepcopy(data)
    altered['works'][0]['collective'] = False
    with pytest.raises(ValueError, match='Unexpected attribution'):
        batch.preflight(None, altered)
