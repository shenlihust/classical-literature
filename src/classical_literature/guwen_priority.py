"""第二优先级古文观止选本批次：只追加缺失作者与代表作草稿。"""
import argparse
import json
import uuid
from pathlib import Path

from .db import PROJECT_ROOT, check_schema, connect
from .dynasties import dynasty_group
from .importer import Normalizer, digest, encode, insert, stable_id
from .priority_one import package_for, plain, prepare, protect, verify_protected
from .song_priority import unchanged_rows

FILE = PROJECT_ROOT / 'data/editorial/guwen-priority-two/curated.json'
SOURCE = 'curated:guwen-priority-two:2026-10-28'
SOURCE_PREFIX = 'guwen-priority-source'


def preflight(db, data):
    if any(not p['is_author'] for p in data['people']):
        raise ValueError('This batch only adds author profiles')
    if len({w['title'] for w in data['works']}) != len(data['works']):
        raise ValueError('Homonymous prose needs disambiguation')
    people_by_name = {p['name']: p for p in data['people']}
    deferred = {r['entry_no'] for r in data['deferred']}
    for row in data['works']:
        if row['entry_no'] in deferred:
            raise ValueError('Deferred work cannot be imported')
        if row['kind'] != 'prose' or row['collective']:
            raise ValueError('This batch only contains reviewed named prose')
        source = row['source']
        if source['anthology_revision'] != 2620091 or not isinstance(source['revision'], int):
            raise ValueError('Unexpected source revision')
        review = row['attribution_review']
        if review['author'] != row['author'] or not review['basis']:
            raise ValueError('Reviewed attribution mismatch')
        if review['mode'] not in {'traditional', 'imperial_edict', 'historical_excerpt'}:
            raise ValueError('Unexpected attribution mode')
        if row.get('recorded_speaker') and (row['author'] == row['recorded_speaker']
                or review['mode'] != 'historical_excerpt' or not row.get('historical_text_source')):
            raise ValueError('Recorded speaker is not the historical-text author')
        p = people_by_name[row['author']]
        names = [p['name'], *p['aliases']]
        if not any(plain(n) in plain(review['evidence_excerpt']) for n in names):
            raise ValueError('Source attribution needs review: ' + row['title'])
        if not review['source']['url'].startswith('https://zh.wikisource.org/'):
            raise ValueError('Unexpected attribution source')
        if any(mark in '\\n'.join(row['body']) for mark in ['〈', '〉', '主页面：', '主頁面：']):
            raise ValueError('Source annotation mixed into prose')
    ids, people, selected, decisions = prepare(db, data)
    mapped = {wid: wid.replace('P1-', 'G2-', 1) for wid, _ in selected}
    selected = [(mapped[wid], row) for wid, row in selected]
    for decision in decisions:
        if decision['state'] == 'selected':
            decision['work_id'] = mapped[decision['work_id']]
    canonical = {r['id']: r['display_name'] for r in db.execute('SELECT id,display_name FROM person')}
    for name, pid in ids.items():
        if pid in canonical and canonical[pid] != name:
            raise ValueError('Alias identity needs review: ' + name)
    return ids, people, selected, decisions


def import_guwen_priority(path=None, *, file=FILE, dry_run=False):
    file = Path(file)
    data = json.loads(file.read_text())
    fingerprint = digest(file.read_bytes())
    with connect(path) as db:
        check_schema(db)
        db.begin_import()
        prior = db.execute('SELECT fingerprint FROM imported_package WHERE source_id=?', (SOURCE,)).fetchone()
        if prior:
            if prior['fingerprint'] != fingerprint:
                raise ValueError('Immutable guwen-priority package changed')
            return {'status': 'reused', 'canonical_rows_changed': 0}
        ids, people, selected, decisions = preflight(db, data)
        before = protect(db)
        old_rows = unchanged_rows(db)
        package, unused_relation = package_for(ids, people, selected, data,
            source_prefix=SOURCE_PREFIX, version_label='古文观止选本代表作草稿')
        if unused_relation is not None:
            raise ValueError('Unexpected non-author relation in guwen batch')
        for wid, row in selected:
            review = row['attribution_review']
            ref = review['source']
            sid = stable_id(SOURCE_PREFIX, 'attribution:' + wid)
            package['sources.json']['sources'].append({
                'id': sid, 'title': ref['page'], 'url': ref['url'],
                'version': str(ref['revision']), 'locator': ref['locator'],
                'capture_kind': 'attribution_reference', 'snapshot_complete': False,
                'checked_on': data['checked_on'], 'usage_note': review['basis'],
                'html_sha256': ref['html_sha256'], 'evidence_excerpt': review['evidence_excerpt']})
            package[wid + '.json']['version']['supporting_source_ids'] = [sid]
            if 'historical_text_source' in row:
                ref = row['historical_text_source']
                sid = stable_id(SOURCE_PREFIX, 'historical-text:' + wid)
                package['sources.json']['sources'].append({
                    'id': sid, 'title': ref['page'], 'url': ref['url'],
                    'version': str(ref['revision']), 'locator': ref['locator'],
                    'capture_kind': 'original_text_reference', 'snapshot_complete': False,
                    'checked_on': data['checked_on'], 'usage_note': '核对史书记言的实际出处。',
                    'html_sha256': ref['html_sha256'], 'evidence_excerpt': ref['excerpt']})
                package[wid + '.json']['version']['supporting_source_ids'].append(sid)
        batch = str(uuid.uuid4())
        insert(db, 'source', id=SOURCE, name='第二优先级古文观止作者与选本代表作', source_kind='editorial_package',
               access_method='local_files', usage_note='完整核对固定选本缺失作者，只追加古代诗文与独立作者草稿。')
        insert(db, 'import_batch', id=batch, source_id=SOURCE, source_revision='v1', status='running')
        records = {}
        for name, payload in package.items():
            value = encode(payload)
            rid = stable_id('guwen-priority-record', name, digest(value.encode()))
            insert(db, 'source_record', id=rid, batch_id=batch, source_id=SOURCE, source_revision='v1',
                   record_key=name, payload=value, sha256=digest(value.encode()), byte_size=len(value.encode()), parse_status='valid')
            insert(db, 'import_batch_record', batch_id=batch, source_record_id=rid, action='captured')
            records[name] = rid
        normalizer = Normalizer(db, package, records, work_ids=[wid for wid, _ in selected], package_source=SOURCE)
        normalizer.sources_and_texts()
        normalizer.persons()
        normalizer.works()
        for wid, row in selected:
            if row['attribution_review']['mode'] in {'traditional', 'imperial_edict'}:
                db.execute("UPDATE work_authorship SET certainty='traditional_attribution' WHERE work_id=?", (wid,))
        for p in people:
            sid = stable_id(SOURCE_PREFIX, 'person:' + p['name'])
            for alias in p['aliases']:
                insert(db, 'person_name', id=stable_id('name', ids[p['name']], 'alias', alias),
                       person_id=ids[p['name']], name=alias, kind='alias', script='Hans', citation_id=normalizer.citation(sid))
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
                   'added_authors': len(people), 'reused_works': sum(r['state'] == 'reused' for r in decisions),
                   'decisions': decisions, 'existing_rows_preserved': True}
        insert(db, 'imported_package', source_id=SOURCE, applied_batch_id=batch, fingerprint=fingerprint)
        db.execute("UPDATE import_batch SET status='applied',summary=?,finished_at=CURRENT_TIMESTAMP WHERE id=?", (encode(summary), batch))
        db.check_constraints()
        db.rollback() if dry_run else db.commit()
        return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(import_guwen_priority(dry_run=args.dry_run), ensure_ascii=False, indent=2))
