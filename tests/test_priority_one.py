import json

import pytest

from classical_literature.db import connect
from classical_literature.importer import digest
from classical_literature.priority_one import CONFUCIUS, FILE, import_priority_one, prepare
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, import_school, snapshot


def test_priority_one_additive_dry_run_and_confucius(loaded_db, tmp_path):
    import_school(loaded_db)
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
        count = db.execute('SELECT count(*) FROM work').fetchone()[0]
    dry = import_priority_one(loaded_db, dry_run=True)
    assert dry['added_authors'] == 10
    assert dry['added_people'] == 11
    assert dry['added_works'] == 24
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        assert db.execute('SELECT count(*) FROM work').fetchone()[0] == count
        assert db.execute('SELECT count(*) FROM person WHERE id=?', (CONFUCIUS,)).fetchone()[0] == 0
    result = import_priority_one(loaded_db)
    assert result['added_works'] == 24
    assert import_priority_one(loaded_db)['status'] == 'reused'
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        preview = Catalog(db, preview=True)
        assert preview.works()['total'] == count + 24
        assert Catalog(db).works()['total'] == 0
        for name, expected in [('元稹', 4), ('晏几道', 3), ('曾巩', 3), ('张九龄', 5), ('白朴', 1)]:
            assert preview.authors(name)[0]['work_count'] == expected
        person = preview.person(CONFUCIUS)
        assert person['is_author'] is False
        assert '不能将' in person['biography']
        assert person['works'] == [] and len(person['related_works']) == 3
        assert preview.person(CONFUCIUS, author_only=True) is None
        assert Catalog(db).person(CONFUCIUS) is None
        assert preview.authors('孔子') == []
        assert db.execute('SELECT count(*) FROM author_profile WHERE person_id=?', (CONFUCIUS,)).fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM work_authorship WHERE person_id=?', (CONFUCIUS,)).fetchone()[0] == 0
        for relation in person['related_works']:
            work = preview.work(relation['id'])
            assert work['related_people'][0]['id'] == CONFUCIUS
            assert work['authors'] == []
        bai = preview.works(q='天净沙·秋', author=preview.authors('白朴')[0]['id'])['items'][0]
        assert bai['form'] == '散曲'
        anonymous = preview.works(q='哥舒歌')['items'][0]
        assert anonymous['attribution_label'] == '西鄙人'
        assert anonymous['authors'] == []
    # 单独发布人物和原有文献也不能泄露仍为草稿的关系。
    with connect(loaded_db) as db:
        wid = result['confucius_relations'][0]
        db.execute("UPDATE person SET status='published' WHERE id=?", (CONFUCIUS,))
        db.execute("""UPDATE work_review SET reviewer_kind='human',reviewer_name='isolated test fixture',
            status='approved' WHERE work_version_id=(SELECT preferred_version_id FROM work WHERE id=?)""", (wid,))
        db.execute("UPDATE work_version SET status='published' WHERE work_id=?", (wid,))
        db.execute("UPDATE work SET status='published' WHERE id=?", (wid,))
        assert Catalog(db).work(wid)['related_people'] == []
        assert Catalog(db).person(CONFUCIUS)['related_works'] == []
        db.execute("UPDATE person_work_relation SET status='published' WHERE work_id=?", (wid,))
        assert Catalog(db).work(wid)['related_people'][0]['id'] == CONFUCIUS
        assert len(Catalog(db).person(CONFUCIUS)['related_works']) == 1
    changed = json.loads(FILE.read_text())
    changed['checked_on'] = '2026-10-29'
    file = tmp_path / 'changed.json'
    file.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match='Immutable priority-one'):
        import_priority_one(loaded_db, file=file)


def test_priority_one_rolls_back_late_relation_failure(loaded_db, tmp_path):
    import_school(loaded_db)
    data = json.loads(FILE.read_text())
    data['analects_work_ids'].append('W01')
    file = tmp_path / 'wrong-relation.json'
    file.write_text(json.dumps(data))
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
        rows = db.execute('SELECT count(*) FROM source_record').fetchone()[0]
    with pytest.raises(ValueError, match='Expected existing Analects'):
        import_priority_one(loaded_db, file=file)
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        assert db.execute('SELECT count(*) FROM person WHERE id=?', (CONFUCIUS,)).fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM person_work_relation').fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM source_record').fetchone()[0] == rows


def test_priority_one_preflight_reuses_alias_and_rejects_variants(loaded_db):
    data = json.loads(FILE.read_text())
    with connect(loaded_db, readonly=True) as db:
        text = db.execute("SELECT display_text FROM work_version WHERE work_id='W01'").fetchone()[0]
        row = data['works'][0]
        row.update(author='李白', title='夜思', aliases=['静夜思'], body=text.splitlines())
        row['source']['body_sha256'] = digest(text.encode())
        data['works'] = [row]
        _, _, selected, decisions = prepare(db, data)
        assert selected == []
        assert decisions[0]['work_id'] == 'W01'
        row['body'] = [text.replace('明月', '圆月')]
        row['source']['body_sha256'] = digest(row['body'][0].encode())
        with pytest.raises(ValueError, match='Same title with different text'):
            prepare(db, data)
        row['source']['body_sha256'] = '0' * 64
        with pytest.raises(ValueError, match='Source body hash'):
            prepare(db, data)
