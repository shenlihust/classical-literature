"""追加许可明确、正文已匹配的开放阅读资料，并保留逐条许可与来源。"""
import argparse
import json
import uuid
from pathlib import Path

from .db import PROJECT_ROOT, connect
from .importer import digest, encode, insert, stable_id
from .reading_expansion import build_items
from .school_expansion import assert_preserved, snapshot

DEFAULT_FILE = PROJECT_ROOT/'data/editorial/open-reading/guwenguanzhi-candidates.json'


def import_open_reading(path=None, *, file=DEFAULT_FILE, dry_run=False):
    file = Path(file)
    data = json.loads(file.read_text())
    fingerprint = digest(file.read_bytes())
    package_id = 'open-reading:'+file.stem
    with connect(path) as db:
        db.begin_import()
        old = db.execute('SELECT fingerprint FROM imported_package WHERE source_id=?', (package_id,)).fetchone()
        if old:
            if old['fingerprint'] != fingerprint:
                raise ValueError('Previously imported open reading package changed')
            return {'status': 'reused', 'works_updated': 0, 'items_added': 0}
        before = snapshot(db)
        old_teaching = {r['id']: encode(dict(r)) for r in db.execute('SELECT * FROM teaching_content')}
        batch = str(uuid.uuid4())
        insert(db, 'source', id=package_id, name='开放阅读资料追加包', source_kind='editorial_package',
               access_method='fixed_revision_files', usage_note='仅追加缺失资料；逐篇记录许可、署名、版本、哈希与改动。')
        insert(db, 'import_batch', id=batch, source_id=package_id, source_revision=fingerprint, status='running')
        touched, count = set(), 0
        for row in data['works']:
            if row['work_id'] in touched:
                raise ValueError('Duplicate work in open reading package')
            source = row['source']
            if source['license'] not in ('MIT', 'CC-BY-4.0', 'CC-BY-SA-4.0', 'CC0-1.0', 'Apache-2.0'):
                raise ValueError('Reading license is not approved')
            work = db.execute('SELECT v.id AS version_id,v.display_text FROM work w JOIN work_version v ON v.id=w.preferred_version_id WHERE w.id=?', (row['work_id'],)).fetchone()
            if not work or work['version_id'] != row['version_id'] or digest(work['display_text'].encode()) != row['canonical_body_sha256']:
                raise ValueError('Canonical work changed or does not match the reading package')
            existing = {r[0] for r in db.execute('SELECT DISTINCT kind FROM teaching_content WHERE work_version_id=?', (work['version_id'],))}
            items = [i for i in build_items(db, work, row) if i['kind'] not in existing]
            if not items:
                continue
            sid = stable_id('open-reading-source', source['repo'], source['revision'])
            db.execute('INSERT INTO source(id,name,base_url,source_kind,access_method,usage_note,checked_at) VALUES (?,?,?,?,?,?,?) ON CONFLICT DO NOTHING',
                       (sid, source['repo'], 'https://github.com/'+source['repo'], 'open_reading_corpus',
                        'fixed_revision_files', 'AI 阅读资料按所列许可提供；尚待逐篇人工终审。', '2026-10-25'))
            docid = stable_id('open-reading-document', sid, source['path'], source.get('record_key', ''))
            metadata = {'attribution': source['attribution'], 'license_url': source['license_url'],
                        'sha256': source['sha256'], 'changes': source['changes'], 'method': source['method']}
            insert(db, 'source_document', id=docid, source_id=sid, title=row['title']+' · 开放译注',
                   url=source['url'], external_id=source['path'], version=source['revision'],
                   license_note=source['license'], rights_status='open_license', capture_kind='fixed_revision_json',
                   snapshot_complete=0, checked_on='2026-10-25', metadata_json=encode(metadata))
            citation = stable_id('open-reading-citation', docid)
            insert(db, 'citation', id=citation, source_document_id=docid,
                   locator=source['path']+'；'+source.get('record_key', '')+'；'+source['changes'], retrieved_at='2026-10-25')
            raw = encode(row)
            rid = stable_id('open-reading-record', package_id, row['work_id'])
            insert(db, 'source_record', id=rid, batch_id=batch, source_id=package_id,
                   source_revision=source['revision'], record_key=row['work_id'], payload=raw,
                   sha256=digest(raw.encode()), byte_size=len(raw.encode()), parse_status='valid')
            insert(db, 'import_batch_record', batch_id=batch, source_record_id=rid, action='captured')
            for number, item in enumerate(items):
                tid = stable_id('open-reading-item', package_id, row['work_id'], str(number))
                insert(db, 'teaching_content', id=tid, work_version_id=work['version_id'], kind=item['kind'],
                       term=item.get('term'), content=item['content'], method=source['method'], revision=1, status='draft')
                for sequence, anchor in enumerate(item['anchors']):
                    insert(db, 'teaching_anchor', teaching_content_id=tid, work_version_id=work['version_id'], sequence=sequence, **anchor)
                insert(db, 'teaching_evidence', teaching_content_id=tid, citation_id=citation,
                       note=source['license']+'；'+source['attribution']+'；'+source['changes'])
            insert(db, 'work_source_mapping', source_record_id=rid, work_id=row['work_id'],
                   work_version_id=work['version_id'], mapping_status='open_reading_supplement')
            touched.add(row['work_id'])
            count += len(items)
        assert_preserved(db, before)
        after = {r['id']: encode(dict(r)) for r in db.execute('SELECT * FROM teaching_content')}
        if any(after.get(k) != v for k, v in old_teaching.items()):
            raise ValueError('Existing reading materials changed')
        result = {'status': 'dry_run' if dry_run else 'applied', 'works_updated': len(touched),
                  'items_added': count, 'existing_rows_preserved': True}
        insert(db, 'imported_package', source_id=package_id, applied_batch_id=batch, fingerprint=fingerprint)
        db.execute("UPDATE import_batch SET status='applied',summary=?,finished_at=CURRENT_TIMESTAMP WHERE id=?", (encode(result), batch))
        db.check_constraints()
        db.rollback() if dry_run else db.commit()
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--file', type=Path, default=DEFAULT_FILE)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(import_open_reading(file=args.file, dry_run=args.dry_run), ensure_ascii=False))
