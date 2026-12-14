import copy
import json

import pytest

from classical_literature import guwen_priority
from classical_literature.db import connect
from classical_literature.importer import digest
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, snapshot
from classical_literature.song_priority import unchanged_rows


def test_guwen_batch_additive_draft_and_immutable(loaded_db, tmp_path):
    with connect(loaded_db) as db:
        db.execute("INSERT INTO app_user(id,display_name) VALUES ('guwen-reader','existing reader')")
        db.execute("INSERT INTO favorite_work(user_id,work_id) VALUES ('guwen-reader','W01')")
        db.commit()
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
        old_rows = unchanged_rows(db)
        total = db.execute('SELECT count(*) FROM work').fetchone()[0]
    dry = guwen_priority.import_guwen_priority(loaded_db, dry_run=True)
    assert (dry['added_authors'], dry['added_works'], dry['reused_works']) == (25, 28, 0)
    with connect(loaded_db, readonly=True) as db:
        assert snapshot(db) == before
    result = guwen_priority.import_guwen_priority(loaded_db)
    assert (result['added_authors'], result['added_works']) == (25, 28)
    assert guwen_priority.import_guwen_priority(loaded_db)['canonical_rows_changed'] == 0
    data = json.loads(guwen_priority.FILE.read_text())
    by_title = {w['title']: w for w in data['works']}
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        after_rows = unchanged_rows(db)
        assert all(rows <= after_rows[t] for t, rows in old_rows.items())
        preview = Catalog(db, preview=True)
        assert preview.works()['total'] == total + 28
        assert Catalog(db).works()['total'] == 0
        for decision in result['decisions']:
            work = preview.work(decision['work_id'])
            row = by_title[decision['title']]
            assert work['status'] == 'draft' and work['kind'] == 'prose'
            assert work['authors'][0]['display_name'] == row['author']
            assert digest(work['display_text'].encode()) == row['source']['body_sha256']
            assert len(work['sources']) >= 2
            review = db.execute('SELECT publication_status FROM work_review WHERE work_version_id=?', (decision['work_id'] + ':v1',)).fetchone()
            assert review[0] == 'draft'
            certainty = db.execute('SELECT certainty FROM work_authorship WHERE work_id=?', (decision['work_id'],)).fetchone()[0]
            assert certainty == ('supported' if row['author'] == '范晔' else 'traditional_attribution')
        for alias, name in [('汉景帝', '刘启'), ('王阳明', '王守仁'), ('鼌错', '晁错'), ('孔稚圭', '孔稚珪')]:
            assert preview.authors(alias)[0]['display_name'] == name
        assert preview.authors('刘秀') == []
        assert preview.authors('西汉文') == []
        assert preview.authors('乐毅') == []
    changed = copy.deepcopy(data)
    changed['checked_on'] = '2026-10-29'
    file = tmp_path / 'changed.json'
    file.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match='Immutable guwen-priority'):
        guwen_priority.import_guwen_priority(loaded_db, file=file)


def test_guwen_batch_late_failure_rolls_back(loaded_db, monkeypatch):
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
        records = db.execute('SELECT count(*) FROM source_record').fetchone()[0]

    def fail(db, before):
        raise ValueError('forced late failure')

    monkeypatch.setattr(guwen_priority, 'verify_protected', fail)
    with pytest.raises(ValueError, match='forced late failure'):
        guwen_priority.import_guwen_priority(loaded_db)
    with connect(loaded_db, readonly=True) as db:
        assert snapshot(db) == before
        assert db.execute('SELECT count(*) FROM source_record').fetchone()[0] == records
        assert db.execute('SELECT count(*) FROM imported_package WHERE source_id=?', (guwen_priority.SOURCE,)).fetchone()[0] == 0


def test_guwen_preflight_identity_text_and_attribution_guards(loaded_db):
    data = json.loads(guwen_priority.FILE.read_text())
    assert len(data['people']) == 25 and len(data['works']) == 28
    works = {w['title']: w for w in data['works']}
    assert '景帝令二千石修职诏' in works
    assert '帝令二千石修职诏' in works['景帝令二千石修职诏']['aliases']
    assert works['光武帝临淄劳耿弇']['author'] == '范晔'
    assert works['光武帝临淄劳耿弇']['recorded_speaker'] == '刘秀'
    assert works['诫兄子严敦书']['body'][0].startswith('援兄子严敦')
    assert '待考' in works['答苏武书']['note']
    assert data['deferred'][0]['candidate_author'] == '乐毅'
    with connect(loaded_db, readonly=True) as db:
        alias = copy.deepcopy(data)
        alias['people'][0]['aliases'].append('李白')
        with pytest.raises(ValueError, match='Alias identity needs review'):
            guwen_priority.preflight(db, alias)
        attribution = copy.deepcopy(data)
        attribution['works'][0]['attribution_review']['author'] = '刘邦'
        with pytest.raises(ValueError, match='Reviewed attribution mismatch'):
            guwen_priority.preflight(db, attribution)
        corrupted = copy.deepcopy(data)
        corrupted['works'][0]['body'][0] += '错误'
        with pytest.raises(ValueError, match='Source body hash mismatch'):
            guwen_priority.preflight(db, corrupted)
        annotations = copy.deepcopy(data)
        annotations['works'][0]['body'][0] += '〈夹注〉'
        with pytest.raises(ValueError, match='Source annotation mixed'):
            guwen_priority.preflight(db, annotations)
        deferred = copy.deepcopy(data)
        deferred['works'][0]['entry_no'] = 70
        with pytest.raises(ValueError, match='Deferred work cannot'):
            guwen_priority.preflight(db, deferred)
