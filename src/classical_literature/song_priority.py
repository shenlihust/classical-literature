"""第二优先级宋词选本批次：只追加缺失词人与代表作草稿。"""
import argparse
import json
import uuid
from pathlib import Path

from .db import PROJECT_ROOT, check_schema, connect
from .dynasties import dynasty_group
from .importer import Normalizer, digest, encode, insert, stable_id
from .priority_one import package_for, plain, prepare, protect, verify_protected

FILE = PROJECT_ROOT / 'data/editorial/song-priority-two/curated.json'
SOURCE = 'curated:song-priority-two:2026-10-28'
SOURCE_PREFIX = 'song-priority-source'


def preflight(db, data):
    if any(not p['is_author'] for p in data['people']):
        raise ValueError('This batch only adds author profiles')
    if len({w['title'] for w in data['works']}) != len(data['works']):
        raise ValueError('Use distinct incipits for homonymous tunes')
    for row in data['works']:
        if row['kind'] != 'ci' or row['collective']:
            raise ValueError('This batch only contains attributed ci texts')
        if row['source']['revision'] != 11128508:
            raise ValueError('Unexpected anthology revision')
        header = plain(row['source']['source_header'])
        # 固定选本原题“馮延已”“呂濱老”“僧揮”均保留在来源中。
        aliases = {'冯延巳': ['冯延已'], '吕本中': ['吕滨老'], '仲殊': ['僧挥']}
        if not any(plain(name) in header for name in [row['author'], *aliases.get(row['author'], [])]):
            raise ValueError('Source attribution mismatch: ' + row['title'])
    ids, people, selected, decisions = prepare(db, data)
    # 上批保留默认 P1 标识，本批使用独立命名空间；134 个题名已先校验唯一。
    mapped = {wid: wid.replace('P1-', 'CI2-', 1) for wid, _ in selected}
    selected = [(mapped[wid], row) for wid, row in selected]
    for decision in decisions:
        if decision['state'] == 'selected':
            decision['work_id'] = mapped[decision['work_id']]
    # 姓名、字号若映射到已有不同姓名的人，不能仅凭同号合并身份。
    canonical = {r['id']: r['display_name'] for r in db.execute('SELECT id,display_name FROM person')}
    for name, pid in ids.items():
        if pid in canonical and canonical[pid] != name:
            raise ValueError('Alias identity needs review: ' + name)
    return ids, people, selected, decisions


def unchanged_rows(db):
    """旧出处、关系、账户等不在本批编辑范围；也逐行保护。"""
    tables = ['source_document', 'citation', 'historical_date', 'person_evidence',
              'person_fact_evidence', 'person_external_id', 'segment', 'work_review',
              'work_version_source', 'work_life_context', 'person_relation', 'app_user',
              'favorite_author', 'favorite_work']
    # 账户含 timestamptz，由 PostgreSQL 序列化，避免 Python JSON 丢失类型或拒绝 datetime。
    return {t: {r[0] for r in db.execute(f'SELECT row_to_json(snapshot_row)::text FROM {t} snapshot_row')} for t in tables}


def import_song_priority(path=None, *, file=FILE, dry_run=False):
    file = Path(file)
    data = json.loads(file.read_text())
    fingerprint = digest(file.read_bytes())
    with connect(path) as db:
        check_schema(db)
        db.begin_import()
        prior = db.execute('SELECT fingerprint FROM imported_package WHERE source_id=?', (SOURCE,)).fetchone()
        if prior:
            if prior['fingerprint'] != fingerprint:
                raise ValueError('Immutable song-priority package changed')
            return {'status': 'reused', 'canonical_rows_changed': 0}
        ids, people, selected, decisions = preflight(db, data)
        before = protect(db)
        old_rows = unchanged_rows(db)
        package, unused_relation = package_for(ids, people, selected, data,
            source_prefix=SOURCE_PREFIX, version_label='宋词选本代表作草稿')
        if unused_relation is not None:
            raise ValueError('Unexpected non-author relation in song batch')
        batch = str(uuid.uuid4())
        insert(db, 'source', id=SOURCE, name='第二优先级词人与选本代表作', source_kind='editorial_package',
               access_method='local_files', usage_note='完整核对固定选本缺失词人，只追加古代词文与独立作者草稿。')
        insert(db, 'import_batch', id=batch, source_id=SOURCE, source_revision='v1', status='running')
        records = {}
        for name, payload in package.items():
            value = encode(payload)
            rid = stable_id('song-priority-record', name, digest(value.encode()))
            insert(db, 'source_record', id=rid, batch_id=batch, source_id=SOURCE, source_revision='v1',
                   record_key=name, payload=value, sha256=digest(value.encode()), byte_size=len(value.encode()), parse_status='valid')
            insert(db, 'import_batch_record', batch_id=batch, source_record_id=rid, action='captured')
            records[name] = rid
        normalizer = Normalizer(db, package, records, work_ids=[wid for wid, _ in selected], package_source=SOURCE)
        normalizer.sources_and_texts()
        normalizer.persons()
        normalizer.works()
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
    print(json.dumps(import_song_priority(dry_run=args.dry_run), ensure_ascii=False, indent=2))
