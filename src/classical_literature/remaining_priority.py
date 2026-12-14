"""Append a source-checked batch of remaining second-priority drafts."""
import argparse
import json
import uuid
from pathlib import Path

from .db import PROJECT_ROOT, check_schema, connect
from .dynasties import dynasty_group
from .importer import Normalizer, digest, encode, insert, stable_id
from .priority_one import package_for, plain, prepare, protect, verify_protected
from .song_priority import unchanged_rows

FILE = PROJECT_ROOT / 'data/editorial/remaining-priority-two/curated.json'
SOURCE = 'curated:remaining-priority-two:2026-10-28'
PREFIX = 'remaining-priority-source'


def preflight(db, data):
    for row in data['works']:
        ref = row['source']
        if row['collective'] or row['kind'] not in {'poem', 'ci', 'prose'}:
            raise ValueError('Unsupported attribution or kind: ' + row['title'])
        if not isinstance(ref['revision'], int) or ref['url'] != f"https://zh.wikisource.org/w/index.php?oldid={ref['revision']}":
            raise ValueError('Source revision is not pinned: ' + row['title'])
        if plain(row['author']) not in plain(ref['source_header']):
            raise ValueError('Source attribution requires review: ' + row['title'])
    ids, people, selected, decisions = prepare(db, data)
    selected = [(wid.replace('P1-', 'R2-', 1), row) for wid, row in selected]
    for decision in decisions:
        if decision['state'] == 'selected':
            decision['work_id'] = decision['work_id'].replace('P1-', 'R2-', 1)
    canonical = {r['id']: r['display_name'] for r in db.execute('SELECT id,display_name FROM person')}
    for name, pid in ids.items():
        if pid in canonical and canonical[pid] != name:
            raise ValueError('Alias identity needs review: ' + name)
    return ids, people, selected, decisions


def import_remaining(path=None, *, file=FILE, dry_run=False, source=SOURCE, prefix=PREFIX,
                     preflight_fn=preflight, package_hook=None, works_hook=None):
    file = Path(file)
    data = json.loads(file.read_text())
    fingerprint = digest(file.read_bytes())
    with connect(path) as db:
        check_schema(db)
        db.begin_import()
        prior = db.execute('SELECT fingerprint FROM imported_package WHERE source_id=?', (source,)).fetchone()
        if prior:
            if prior['fingerprint'] != fingerprint:
                raise ValueError('Immutable package changed')
            return {'status': 'reused', 'canonical_rows_changed': 0}
        ids, people, selected, decisions = preflight_fn(db, data)
        before = protect(db)
        old_rows = unchanged_rows(db)
        package, relation = package_for(ids, people, selected, data, source_prefix=prefix,
                                        version_label='第二优先级代表作草稿')
        if relation is not None:
            raise ValueError('Unexpected relation')
        for source_ref in package['sources.json']['sources']:
            source_ref['usage_note'] = '采用核定底本原文；人物介绍独立整理，未复制现代译注。'
        for wid, row in selected:
            if row.get('form'):
                package[wid + '.json']['form'] = row['form']
        if package_hook is not None:
            package_hook(package, selected, data)
        batch = str(uuid.uuid4())
        insert(db, 'source', id=source, name='第二优先级剩余作者与代表作', source_kind='editorial_package',
               access_method='local_files', usage_note='核对固定底本与别名，查重后只追加草稿。')
        insert(db, 'import_batch', id=batch, source_id=source, source_revision='v1', status='running')
        records = {}
        for name, payload in package.items():
            value = encode(payload)
            rid = stable_id('remaining-priority-record', source, name, digest(value.encode()))
            insert(db, 'source_record', id=rid, batch_id=batch, source_id=source, source_revision='v1',
                   record_key=name, payload=value, sha256=digest(value.encode()),
                   byte_size=len(value.encode()), parse_status='valid')
            insert(db, 'import_batch_record', batch_id=batch, source_record_id=rid, action='captured')
            records[name] = rid
        normalizer = Normalizer(db, package, records, work_ids=[wid for wid, _ in selected], package_source=source)
        normalizer.sources_and_texts()
        normalizer.persons()
        normalizer.works()
        if works_hook is not None:
            works_hook(db, selected)
        for person in people:
            sid = stable_id(prefix, 'person:' + person['name'])
            for alias in person['aliases']:
                insert(db, 'person_name', id=stable_id('name', ids[person['name']], 'alias', alias),
                       person_id=ids[person['name']], name=alias, kind='alias', script='Hans',
                       citation_id=normalizer.citation(sid))
        for wid, row in selected:
            for dimension, name in [('dynasty', dynasty_group(row['dynasty'])), ('attribution', row['author'])]:
                tid = stable_id(dimension, name)
                db.execute('INSERT INTO taxonomy_term(id,dimension,name,aliases,applicable_kinds,definition) VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING',
                           (tid, dimension, name, '', 'poem,ci,prose', '作品时代与署名'))
                insert(db, 'work_term', work_id=wid, term_id=tid, origin='editorial', review_status='ai_reviewed')
            stored = db.execute('SELECT display_text FROM work_version WHERE id=?', (wid + ':v1',)).fetchone()[0]
            rebuilt = '\n'.join(r[0] for r in db.execute("SELECT text FROM segment WHERE work_version_id=? AND kind='paragraph' ORDER BY ordinal", (wid + ':v1',)))
            if stored != rebuilt or digest(stored.encode()) != row['source']['body_sha256']:
                raise ValueError('Text roundtrip mismatch: ' + wid)
        verify_protected(db, before)
        after_rows = unchanged_rows(db)
        for table, rows in old_rows.items():
            if not rows <= after_rows[table]:
                raise ValueError('Existing row changed: ' + table)
        summary = {'status': 'dry_run' if dry_run else 'applied', 'added_works': len(selected),
                   'added_authors': len(people), 'decisions': decisions, 'existing_rows_preserved': True}
        insert(db, 'imported_package', source_id=source, applied_batch_id=batch, fingerprint=fingerprint)
        db.execute("UPDATE import_batch SET status='applied',summary=?,finished_at=CURRENT_TIMESTAMP WHERE id=?",
                   (encode(summary), batch))
        db.check_constraints()
        db.rollback() if dry_run else db.commit()
        return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(import_remaining(dry_run=args.dry_run), ensure_ascii=False, indent=2))
