"""将乐毅的传统书信署名和刘向的选本编纂关系作为草稿核定。"""
import argparse
import json
import uuid
from pathlib import Path

from .db import PROJECT_ROOT, check_schema, connect
from .importer import Normalizer, digest, encode, insert, stable_id
from .priority_one import package_for, plain, protect, verify_protected
from .song_priority import unchanged_rows

FILE = PROJECT_ROOT / 'data/editorial/leyi-attribution/curated.json'
SOURCE = 'curated:leyi-attribution:2026-10-28'
PREFIX = 'leyi-attribution-source'
PERSON = stable_id('priority-person', '乐毅')


def import_leyi_attribution(path=None, *, file=FILE, dry_run=False):
    file = Path(file)
    data = json.loads(file.read_text())
    fingerprint = digest(file.read_bytes())
    with connect(path) as db:
        check_schema(db)
        db.begin_import()
        prior = db.execute('SELECT fingerprint FROM imported_package WHERE source_id=?', (SOURCE,)).fetchone()
        if prior:
            if prior['fingerprint'] != fingerprint:
                raise ValueError('Immutable leyi attribution package changed')
            return {'status': 'reused', 'canonical_rows_changed': 0}
        constraint = db.execute("""SELECT pg_get_constraintdef(oid) FROM pg_constraint
            WHERE conrelid='person_work_relation'::regclass
            AND conname='person_work_relation_relation_check'""").fetchone()
        if not constraint:
            raise ValueError('Missing person-work relation constraint')
        definition = constraint[0]
        if 'traditional_author' not in definition or 'collection_editor' not in definition:
            if 'recorded_teaching' not in definition or 'traditional_author' in definition or 'collection_editor' in definition:
                raise ValueError('Unexpected relation constraint; inspect before changing')
            db.execute('ALTER TABLE person_work_relation DROP CONSTRAINT person_work_relation_relation_check')
            db.execute("""ALTER TABLE person_work_relation ADD CONSTRAINT person_work_relation_relation_check
                CHECK (relation IN ('recorded_teaching','traditional_author','collection_editor'))""")
        w = db.execute('''SELECT w.display_title,w.status,v.id,v.display_text,v.status AS version_status
            FROM work w JOIN work_version v ON v.id=w.preferred_version_id WHERE w.id=?''', (data['work_id'],)).fetchone()
        if (not w or w['display_title'] != data['work_title'] or w['status'] != 'draft'
                or w['version_status'] != 'draft' or digest(w['display_text'].encode()) != data['body_sha256']):
            raise ValueError('Existing work or original text changed; stop for review')
        if data['person']['name'] != '乐毅' or not data['person']['is_author']:
            raise ValueError('Unexpected person')
        names = {plain(data['person']['name']), *(plain(x) for x in data['person']['aliases'])}
        for row in db.execute('SELECT p.id,p.display_name,n.name FROM person p LEFT JOIN person_name n ON n.person_id=p.id'):
            if plain(row['display_name']) in names or row['name'] and plain(row['name']) in names:
                raise ValueError('Person or alias already exists; inspect identity')
        if db.execute('SELECT 1 FROM person WHERE id=?', (PERSON,)).fetchone():
            raise ValueError('Person id already exists')
        rows = [dict(r) for r in db.execute('''SELECT a.* FROM work_authorship a JOIN person p ON p.id=a.person_id
            WHERE a.work_id=? AND p.id=? AND p.display_name='刘向' ''', (data['work_id'], data['compiler_id']))]
        if len(rows) != 1 or rows[0]['role'] != 'author':
            raise ValueError('Existing compiler attribution changed; stop for review')
        if db.execute('SELECT 1 FROM person_work_relation WHERE work_id=? AND relation IN (?,?)',
                      (data['work_id'], 'traditional_author', 'collection_editor')).fetchone():
            raise ValueError('Existing relationship needs review')
        before = protect(db)
        before[1]['work_authorship'].remove(encode(rows[0]))
        old_rows = unchanged_rows(db)
        package, relation = package_for({'乐毅': PERSON}, [data['person']], [], data,
                                        source_prefix=PREFIX, version_label='署名关系核对草稿')
        if relation is not None:
            raise ValueError('Unexpected relation in source package')
        batch = str(uuid.uuid4())
        insert(db, 'source', id=SOURCE, name='乐毅与战国策署名关系核对', source_kind='editorial_package',
               access_method='local_files', usage_note='新增草稿关系；保留现有正文和版本。')
        insert(db, 'import_batch', id=batch, source_id=SOURCE, source_revision='v1', status='running')
        records = {}
        for name, payload in package.items():
            value = encode(payload)
            rid = stable_id('leyi-attribution-record', name, digest(value.encode()))
            insert(db, 'source_record', id=rid, batch_id=batch, source_id=SOURCE, source_revision='v1',
                   record_key=name, payload=value, sha256=digest(value.encode()), byte_size=len(value.encode()), parse_status='valid')
            insert(db, 'import_batch_record', batch_id=batch, source_record_id=rid, action='captured')
            records[name] = rid
        normalizer = Normalizer(db, package, records, work_ids=[], package_source=SOURCE)
        normalizer.sources_and_texts()
        normalizer.persons()
        author_source = stable_id(PREFIX, 'person:乐毅')
        compiler_source = stable_id(PREFIX, 'person:乐毅:support:1')
        author_citation = normalizer.citation(author_source)
        compiler_citation = normalizer.citation(compiler_source)
        db.execute("UPDATE work_authorship SET role='compiler' WHERE work_id=? AND person_id=? AND role='author'",
                   (data['work_id'], data['compiler_id']))
        insert(db, 'work_authorship', work_id=data['work_id'], person_id=PERSON, role='author',
               certainty='traditional_attribution', citation_id=author_citation, display_order=0)
        for pid, kind, note, citation in [(PERSON, 'traditional_author', data['author_note'], author_citation),
                                          (data['compiler_id'], 'collection_editor', data['compiler_note'], compiler_citation)]:
            insert(db, 'person_work_relation', person_id=pid, work_id=data['work_id'], relation=kind,
                   note=note, citation_id=citation, status='draft')
        insert(db, 'revision_log', id=str(uuid.uuid4()), entity_table='work_authorship',
               entity_id=data['work_id'] + ':' + data['compiler_id'], revision=1, action='correct_role',
               actor='editorial', reason='刘向由本篇作者改为《战国策》编纂者；草稿证据与原记录见本批。')
        verify_protected(db, before)
        after_rows = unchanged_rows(db)
        for table, rows_before in old_rows.items():
            if not rows_before <= after_rows[table]:
                raise ValueError('Existing row changed: ' + table)
        current = db.execute('SELECT display_text FROM work_version WHERE id=?', (w['id'],)).fetchone()[0]
        if digest(current.encode()) != data['body_sha256']:
            raise ValueError('Existing text changed')
        result = {'status': 'dry_run' if dry_run else 'applied', 'person_id': PERSON, 'work_id': data['work_id'],
                  'author_relation': 'traditional_author', 'compiler_relation': 'collection_editor',
                  'relationship_status': 'draft', 'old_author_role_corrected': 'compiler',
                  'existing_text_preserved': True}
        insert(db, 'imported_package', source_id=SOURCE, applied_batch_id=batch, fingerprint=fingerprint)
        db.execute("UPDATE import_batch SET status='applied',summary=?,finished_at=CURRENT_TIMESTAMP WHERE id=?",
                   (encode(result), batch))
        db.check_constraints()
        db.rollback() if dry_run else db.commit()
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    print(json.dumps(import_leyi_attribution(dry_run=parser.parse_args().dry_run), ensure_ascii=False, indent=2))
