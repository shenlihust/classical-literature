import copy
import json

import pytest

from classical_literature import song_priority
from classical_literature.db import connect
from classical_literature.importer import digest
from classical_literature.priority_one import prepare
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, snapshot


def test_song_batch_additive_draft_and_immutable(loaded_db, tmp_path):
    with connect(loaded_db) as db:
        db.execute("INSERT INTO app_user(id,display_name) VALUES ('existing-user','existing account')")
        db.execute("INSERT INTO favorite_work(user_id,work_id) VALUES ('existing-user','W01')")
        db.commit()
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
        account_before = song_priority.unchanged_rows(db)
    dry = song_priority.import_song_priority(loaded_db, dry_run=True)
    assert dry['added_authors'] == 62 and dry['added_works'] == 134
    with connect(loaded_db, readonly=True) as db:
        assert snapshot(db) == before
    result = song_priority.import_song_priority(loaded_db)
    assert result['added_authors'] == 62 and result['added_works'] == 134
    assert song_priority.import_song_priority(loaded_db)['canonical_rows_changed'] == 0
    data = json.loads(song_priority.FILE.read_text())
    by_title = {w['title']: w for w in data['works']}
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        account_after = song_priority.unchanged_rows(db)
        assert account_after['app_user'] == account_before['app_user']
        assert account_after['favorite_work'] == account_before['favorite_work']
        preview = Catalog(db, preview=True)
        assert preview.works()['total'] == 154
        assert Catalog(db).works()['total'] == 0
        for decision in result['decisions']:
            work = preview.work(decision['work_id'])
            row = by_title[decision['title']]
            assert work['kind'] == 'ci' and work['status'] == 'draft'
            assert work['authors'][0]['display_name'] == row['author']
            assert digest(work['display_text'].encode()) == row['source']['body_sha256']
            assert len(work['sources']) == 1
        assert preview.authors('冯延巳')[0]['dynasty'] == '南唐'
        assert preview.authors('吴文英')[0]['work_count'] == 25
        assert preview.authors('吕滨老')[0]['display_name'] == '吕本中'
        assert preview.authors('僧挥')[0]['display_name'] == '仲殊'
    changed = copy.deepcopy(data)
    changed['checked_on'] = '2026-10-29'
    file = tmp_path / 'changed.json'
    file.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match='Immutable song-priority'):
        song_priority.import_song_priority(loaded_db, file=file)


def test_song_batch_late_failure_rolls_back(loaded_db, monkeypatch):
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
        source_rows = db.execute('SELECT count(*) FROM source_record').fetchone()[0]

    def fail_after_normalization(db, before):
        raise ValueError('forced late failure')

    monkeypatch.setattr(song_priority, 'verify_protected', fail_after_normalization)
    with pytest.raises(ValueError, match='forced late failure'):
        song_priority.import_song_priority(loaded_db)
    with connect(loaded_db, readonly=True) as db:
        assert snapshot(db) == before
        assert db.execute('SELECT count(*) FROM source_record').fetchone()[0] == source_rows
        assert db.execute('SELECT count(*) FROM imported_package WHERE source_id=?', (song_priority.SOURCE,)).fetchone()[0] == 0


def test_song_preflight_alias_and_source_conflicts(loaded_db):
    data = json.loads(song_priority.FILE.read_text())
    with connect(loaded_db, readonly=True) as db:
        wrong_alias = copy.deepcopy(data)
        wrong_alias['people'][0]['aliases'].append('李白')
        with pytest.raises(ValueError, match='Alias identity needs review'):
            song_priority.preflight(db, wrong_alias)
        wrong_source = copy.deepcopy(data)
        wrong_source['works'][0]['source']['source_header'] = '木兰花（李白）'
        with pytest.raises(ValueError, match='Source attribution mismatch'):
            song_priority.preflight(db, wrong_source)
        corrupted = copy.deepcopy(data)
        corrupted['works'][0]['body'][0] += '错误'
        with pytest.raises(ValueError, match='Source body hash mismatch'):
            song_priority.preflight(db, corrupted)
        text = db.execute("SELECT display_text FROM work_version WHERE work_id='W01'").fetchone()[0]
        duplicate = copy.deepcopy(data)
        row = duplicate['works'][0]
        row.update(author='李白', title='静夜思别题', aliases=['静夜思'], body=text.splitlines())
        row['source']['body_sha256'] = digest(text.encode())
        duplicate['works'] = [row]
        _, _, selected, decisions = prepare(db, duplicate)
        assert selected == [] and decisions[0]['work_id'] == 'W01'
