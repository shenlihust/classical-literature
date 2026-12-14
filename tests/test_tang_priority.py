import copy
import json

import pytest

from classical_literature import tang_priority
from classical_literature.db import connect
from classical_literature.importer import digest
from classical_literature.priority_one import import_priority_one
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, import_school, snapshot
from classical_literature.song_priority import unchanged_rows


def test_tang_batch_additive_draft_and_immutable(loaded_db, tmp_path):
    import_school(loaded_db)
    import_priority_one(loaded_db)
    with connect(loaded_db) as db:
        db.execute("INSERT INTO app_user(id,display_name) VALUES ('tang-reader','existing reader')")
        db.execute("INSERT INTO favorite_work(user_id,work_id) VALUES ('tang-reader','W01')")
        db.commit()
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
        old_rows = unchanged_rows(db)
        total = db.execute('SELECT count(*) FROM work').fetchone()[0]
    dry = tang_priority.import_tang_priority(loaded_db, dry_run=True)
    assert (dry['added_authors'], dry['added_works'], dry['reused_works']) == (40, 62, 2)
    with connect(loaded_db, readonly=True) as db:
        assert snapshot(db) == before
    result = tang_priority.import_tang_priority(loaded_db)
    assert (result['added_authors'], result['added_works'], result['reused_works']) == (40, 62, 2)
    assert tang_priority.import_tang_priority(loaded_db)['canonical_rows_changed'] == 0
    data = json.loads(tang_priority.FILE.read_text())
    by_title = {w['title']: w for w in data['works']}
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        after_rows = unchanged_rows(db)
        assert all(rows <= after_rows[t] for t, rows in old_rows.items())
        preview = Catalog(db, preview=True)
        assert preview.works()['total'] == total + 62
        assert Catalog(db).works()['total'] == 0
        for decision in result['decisions']:
            work = preview.work(decision['work_id'])
            row = by_title[decision['title']]
            assert work['status'] == 'draft' and work['kind'] == 'poem'
            if decision['state'] == 'reused':
                assert work['authors'] == []
                continue
            assert work['authors'][0]['display_name'] == row['author']
            assert digest(work['display_text'].encode()) == row['source']['body_sha256']
            assert len(work['sources']) == 1
        for alias, name in [('唐玄宗', '李隆基'), ('刘慎虚', '刘眘虚'), ('朱庆馀', '朱庆余')]:
            assert preview.authors(alias)[0]['display_name'] == name
        assert preview.authors('西鄙人') == []
        assert preview.authors('无名氏') == []
    changed = copy.deepcopy(data)
    changed['checked_on'] = '2026-10-29'
    file = tmp_path / 'changed.json'
    file.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match='Immutable tang-priority'):
        tang_priority.import_tang_priority(loaded_db, file=file)


def test_tang_batch_late_failure_rolls_back(loaded_db, monkeypatch):
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
        records = db.execute('SELECT count(*) FROM source_record').fetchone()[0]

    def fail(db, before):
        raise ValueError('forced late failure')

    monkeypatch.setattr(tang_priority, 'verify_protected', fail)
    with pytest.raises(ValueError, match='forced late failure'):
        tang_priority.import_tang_priority(loaded_db)
    with connect(loaded_db, readonly=True) as db:
        assert snapshot(db) == before
        assert db.execute('SELECT count(*) FROM source_record').fetchone()[0] == records
        assert db.execute('SELECT count(*) FROM imported_package WHERE source_id=?', (tang_priority.SOURCE,)).fetchone()[0] == 0


def test_tang_preflight_identity_source_and_text_guards(loaded_db):
    data = json.loads(tang_priority.FILE.read_text())
    assert len(data['people']) == 40 and len(data['works']) == 64
    poems = {w['title']: w for w in data['works']}
    assert poems['贼退示官吏']['body'][0].startswith('癸卯岁')
    assert poems['石鱼湖上醉歌并序']['body'][0].startswith('漫叟以公田米酿酒')
    assert poems['金陵图']['body'][0].startswith('江雨霏霏')
    assert all('一作' not in '\n'.join(w['body']) and '一本无' not in '\n'.join(w['body']) for w in data['works'])
    with connect(loaded_db, readonly=True) as db:
        alias = copy.deepcopy(data)
        alias['people'][0]['aliases'].append('李白')
        with pytest.raises(ValueError, match='Alias identity needs review'):
            tang_priority.preflight(db, alias)
        source = copy.deepcopy(data)
        source['works'][0]['source']['source_header'] = '作者：李白'
        with pytest.raises(ValueError, match='Poem-page attribution needs review'):
            tang_priority.preflight(db, source)
        corrupted = copy.deepcopy(data)
        corrupted['works'][0]['body'][0] += '错误'
        with pytest.raises(ValueError, match='Source body hash mismatch'):
            tang_priority.preflight(db, corrupted)
