import copy
import json

import pytest

from classical_literature import leyi_attribution as leyi
from classical_literature.db import connect
from classical_literature.importer import digest
from classical_literature.repository import Catalog
from classical_literature.school_expansion import snapshot


@pytest.fixture
def target(loaded_db, tmp_path):
    data = json.loads(leyi.FILE.read_text())
    data['work_id'] = 'W01'
    data['compiler_id'] = 'existing-compiler'
    with connect(loaded_db) as db:
        w = db.execute("SELECT w.display_title,v.display_text FROM work w JOIN work_version v ON v.id=w.preferred_version_id WHERE w.id='W01'").fetchone()
        data['work_title'] = w['display_title']
        data['body_sha256'] = digest(w['display_text'].encode())
        citation = db.execute("SELECT citation_id FROM work_authorship WHERE work_id='W01'").fetchone()[0]
        db.execute("DELETE FROM work_authorship WHERE work_id='W01'")
        db.execute("INSERT INTO person(id,display_name,dynasty,status,identity_match,revision) VALUES ('existing-compiler','刘向','西汉','draft','test',1)")
        db.execute("INSERT INTO author_profile(person_id,biography,style_summary,style_method,revision,status) VALUES ('existing-compiler','刘向','考订','test',1,'draft')")
        db.execute("INSERT INTO person_name(id,person_id,name,kind) VALUES ('existing-compiler-name','existing-compiler','刘向','display')")
        db.execute("INSERT INTO work_authorship(work_id,person_id,role,certainty,citation_id,display_order) VALUES ('W01','existing-compiler','author','supported',?,0)", (citation,))
        db.execute("ALTER TABLE person_work_relation DROP CONSTRAINT person_work_relation_relation_check")
        db.execute("ALTER TABLE person_work_relation ADD CONSTRAINT person_work_relation_relation_check CHECK (relation IN ('recorded_teaching'))")
        db.commit()
    file = tmp_path / 'curated.json'
    file.write_text(json.dumps(data, ensure_ascii=False))
    return loaded_db, file, data


def test_leyi_import_draft_roles_and_visibility(target):
    path, file, data = target
    with connect(path, readonly=True) as db:
        before = snapshot(db)
        old_text = db.execute("SELECT display_text FROM work_version WHERE work_id='W01'").fetchone()[0]
    assert leyi.import_leyi_attribution(path, file=file, dry_run=True)['status'] == 'dry_run'
    with connect(path, readonly=True) as db:
        assert snapshot(db) == before
        definition = db.execute("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid='person_work_relation'::regclass AND conname='person_work_relation_relation_check'").fetchone()[0]
        assert 'traditional_author' not in definition
    assert leyi.import_leyi_attribution(path, file=file)['status'] == 'applied'
    assert leyi.import_leyi_attribution(path, file=file)['status'] == 'reused'
    with connect(path) as db:
        assert db.execute("SELECT display_text FROM work_version WHERE work_id='W01'").fetchone()[0] == old_text
        assert db.execute("SELECT role FROM work_authorship WHERE work_id='W01' AND person_id='existing-compiler'").fetchone()[0] == 'compiler'
        assert {tuple(r) for r in db.execute("SELECT relation,status FROM person_work_relation WHERE work_id='W01'")} == {('traditional_author', 'draft'), ('collection_editor', 'draft')}
        preview = Catalog(db, preview=True)
        assert [p['display_name'] for p in preview.work('W01')['authors']] == ['乐毅']
        assert preview.authors('乐毅')[0]['work_count'] == 1
        assert preview.person(leyi.PERSON, author_only=True)['works'][0]['id'] == 'W01'
        assert {p['display_name'] for p in preview.work('W01')['related_people']} == {'乐毅', '刘向'}
        assert Catalog(db).work('W01') is None
        # 正文和关系先发布时，仍不能通过作者筛选泄露草稿人物。
        db.execute("UPDATE work_review SET reviewer_kind='human',reviewer_name='fixture',status='approved' WHERE work_version_id=(SELECT preferred_version_id FROM work WHERE id='W01')")
        db.execute("UPDATE work_version SET status='published' WHERE work_id='W01'")
        db.execute("UPDATE work SET status='published' WHERE id='W01'")
        db.execute("UPDATE person_work_relation SET status='published' WHERE work_id='W01' AND relation='traditional_author'")
        assert Catalog(db).works(author=leyi.PERSON)['total'] == 0
        assert Catalog(db).work('W01')['authors'] == []
        db.execute("UPDATE person_work_relation SET status='draft' WHERE work_id='W01' AND relation='traditional_author'")
        # 人物和正文先发布时，传统署名及编纂关系仍需单独发布。
        db.execute("UPDATE person SET status='published' WHERE id IN (?,?)", (leyi.PERSON, 'existing-compiler'))
        db.execute("UPDATE author_profile SET status='published' WHERE person_id IN (?,?)", (leyi.PERSON, 'existing-compiler'))
        public = Catalog(db)
        assert public.work('W01')['authors'] == []
        assert public.work('W01')['attribution_label'] != '刘向'
        assert public.works(author=leyi.PERSON)['total'] == 0
        assert public.authors('乐毅')[0]['work_count'] == 0
        assert public.person(leyi.PERSON)['related_works'] == []
        db.execute("UPDATE person_work_relation SET status='published' WHERE work_id='W01' AND relation='traditional_author'")
        assert [p['display_name'] for p in public.work('W01')['authors']] == ['乐毅']
        assert public.works(author=leyi.PERSON)['total'] == 1
        assert public.authors('乐毅')[0]['work_count'] == 1
        assert len(public.person(leyi.PERSON)['related_works']) == 1
        assert all(p['display_name'] != '刘向' for p in public.work('W01')['related_people'])


def test_leyi_preflight_and_late_failure_roll_back(target, tmp_path, monkeypatch):
    path, file, data = target
    with connect(path, readonly=True) as db:
        before = snapshot(db)
    changed = copy.deepcopy(data)
    changed['body_sha256'] = '0' * 64
    bad = tmp_path / 'bad.json'
    bad.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match='original text changed'):
        leyi.import_leyi_attribution(path, file=bad)

    def fail(db, before):
        raise ValueError('forced late failure')

    monkeypatch.setattr(leyi, 'verify_protected', fail)
    with pytest.raises(ValueError, match='forced late failure'):
        leyi.import_leyi_attribution(path, file=file)
    with connect(path, readonly=True) as db:
        assert snapshot(db) == before
        assert db.execute("SELECT role FROM work_authorship WHERE work_id='W01' AND person_id='existing-compiler'").fetchone()[0] == 'author'
        assert db.execute('SELECT count(*) FROM person WHERE id=?', (leyi.PERSON,)).fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM imported_package WHERE source_id=?', (leyi.SOURCE,)).fetchone()[0] == 0
