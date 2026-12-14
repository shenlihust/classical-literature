"""逐作者目录扩充包；只追加公版正文，所有旧正文、作者与阅读资料保持原样。"""
import argparse
import json
import uuid

from .db import PROJECT_ROOT, check_schema, connect
from .importer import Normalizer, digest, encode, insert, stable_id
from .school_expansion import DIRECTORY, assert_preserved, build_package, snapshot

SOURCE = 'curated:author-catalogs:2026-10-25'
FILE = PROJECT_ROOT/'data/editorial/author-coverage/curated.json'


def import_authors(path=None, *, dry_run=False):
    data = json.loads(FILE.read_text())
    fingerprint = digest(FILE.read_bytes())
    with connect(path) as db:
        check_schema(db)
        db.begin_import()
        prior = db.execute('SELECT fingerprint FROM imported_package WHERE source_id=?', (SOURCE,)).fetchone()
        if prior:
            if prior['fingerprint'] != fingerprint:
                raise ValueError('Immutable author catalog package changed')
            return {'status': 'reused', 'canonical_rows_changed': 0}
        before = snapshot(db)
        teaching_before = {r['id']: encode(dict(r)) for r in db.execute('SELECT * FROM teaching_content')}
        package, ids, metadata, matched, (_, mao_sid, _) = build_package(db, DIRECTORY, data=data, match_titles=False, work_prefix='REF')
        package['sources.json']['sources'] = [s for s in package['sources.json']['sources'] if s['id'] != mao_sid]
        if package['people.json']['persons']:
            raise ValueError('This package only extends existing authors')
        batch = str(uuid.uuid4())
        insert(db, 'source', id=SOURCE, name='历代作者公版诗文补充', source_kind='editorial_package',
               access_method='local_files', usage_note='逐作者完整目录核对后选入；章回、异文、组篇重叠另列。未复制现代译注。')
        insert(db, 'import_batch', id=batch, source_id=SOURCE, source_revision='v1', status='running')
        records = {}
        for name, payload in package.items():
            value = encode(payload)
            rid = stable_id('author-expansion-record', name, digest(value.encode()))
            insert(db, 'source_record', id=rid, batch_id=batch, source_id=SOURCE, source_revision='v1', record_key=name,
                   payload=value, sha256=digest(value.encode()), byte_size=len(value.encode()), parse_status='valid')
            insert(db, 'import_batch_record', batch_id=batch, source_record_id=rid, action='captured')
            records[name] = rid
        normalizer = Normalizer(db, package, records, work_ids=ids, package_source=SOURCE)
        normalizer.sources_and_texts()
        normalizer.works()
        for wid, values in metadata.items():
            for dimension, name in values.items():
                tid = stable_id(dimension, name)
                db.execute('INSERT INTO taxonomy_term(id,dimension,name,aliases,applicable_kinds,definition) VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING',
                           (tid, dimension, name, '', 'poem,ci,prose', '作者署名与成文年代。'))
                insert(db, 'work_term', work_id=wid, term_id=tid, origin='editorial', review_status='ai_reviewed')
            actual = db.execute('SELECT display_text FROM work_version WHERE id=?', (wid+':v1',)).fetchone()[0]
            rebuilt = '\n'.join(r[0] for r in db.execute("SELECT text FROM segment WHERE work_version_id=? AND kind='paragraph' ORDER BY ordinal", (wid+':v1',)))
            if actual != rebuilt or actual != package[wid+'.json']['version']['display_text']:
                raise ValueError('Text roundtrip mismatch: '+wid)
        assert_preserved(db, before)
        teaching_after = {r['id']: encode(dict(r)) for r in db.execute('SELECT * FROM teaching_content')}
        if teaching_after != teaching_before:
            raise ValueError('Existing reading materials changed')
        summary = {'status': 'dry_run' if dry_run else 'applied', 'added_works': len(ids),
                   'authors_extended': len({r['author'] for r in data['works']}),
                   'reused_existing': len(matched)-len(ids), 'existing_rows_preserved': True}
        insert(db, 'imported_package', source_id=SOURCE, applied_batch_id=batch, fingerprint=fingerprint)
        db.execute("UPDATE import_batch SET status='applied',summary=?,finished_at=CURRENT_TIMESTAMP WHERE id=?", (encode(summary), batch))
        db.check_constraints()
        db.rollback() if dry_run else db.commit()
        return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    print(json.dumps(import_authors(dry_run=parser.parse_args().dry_run), ensure_ascii=False))
