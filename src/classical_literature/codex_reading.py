"""导入 Codex 独立整理的逐篇阅读稿；原文、旧译注与发布状态保持。"""
import argparse
import json
import uuid
from pathlib import Path

from .db import PROJECT_ROOT, connect
from .importer import digest, encode, insert, stable_id
from .reading_expansion import build_items
from .school_expansion import assert_preserved, snapshot

DIRECTORY = PROJECT_ROOT/'data/editorial/codex-reading/generated'


def import_codex_readings(path=None, *, directory=DIRECTORY, files=None, dry_run=False):
    selected = sorted(Path(directory).glob('*.json')) if files is None else [Path(f) for f in files]
    result = {'status': 'dry_run' if dry_run else 'applied', 'works_updated': 0, 'items_added': 0,
              'packages_reused': 0, 'existing_rows_preserved': True}
    with connect(path) as db:
        db.begin_import()
        before = snapshot(db)
        teaching_before = {r['id']: encode(dict(r)) for r in db.execute('SELECT * FROM teaching_content')}
        for file in selected:
            raw = file.read_text()
            row = json.loads(raw)
            source_id = 'editorial:codex-reading:'+row['work_id']
            fingerprint = digest(file.read_bytes())
            previous = db.execute('SELECT fingerprint FROM imported_package WHERE source_id=?', (source_id,)).fetchone()
            if previous:
                if previous['fingerprint'] != fingerprint:
                    raise ValueError('Previously imported Codex reading changed: '+file.name)
                result['packages_reused'] += 1
                continue
            if row['method'] != 'codex_original_reading' or row['license'] != 'CC-BY-SA-4.0':
                raise ValueError('Unexpected Codex method/license')
            provenance = row['provenance']
            if provenance['provider'] != 'OpenAI Codex' or not provenance['model']:
                raise ValueError('Missing Codex provenance')
            work = db.execute('SELECT w.id,v.id AS version_id,v.display_text FROM work w JOIN work_version v ON v.id=w.preferred_version_id WHERE w.id=?', (row['work_id'],)).fetchone()
            if not work or work['version_id'] != row['version_id'] or digest(work['display_text'].encode()) != row['canonical_body_sha256']:
                raise ValueError('Codex reading targets another original/version')
            items = build_items(db, work, row)
            if {i['kind'] for i in items} != {'translation', 'annotation', 'background', 'appreciation'}:
                raise ValueError('Codex reading must provide all four reading types')
            existing = {r[0] for r in db.execute('SELECT DISTINCT kind FROM teaching_content WHERE work_version_id=?', (row['version_id'],))}
            items = [i for i in items if i['kind'] not in existing]
            if not items:
                continue
            batch = str(uuid.uuid4())
            insert(db, 'source', id=source_id, name=row['title']+' · Codex 独立整理',
                   source_kind='editorial_package', access_method='codex_structured_generation',
                   usage_note=provenance['scope'], checked_at=provenance['generated_at'])
            insert(db, 'import_batch', id=batch, source_id=source_id, source_revision=provenance['prompt_version'], status='running')
            docid = stable_id('codex-reading-document', row['work_id'])
            citation = stable_id('codex-reading-citation', docid)
            metadata = {**provenance, 'attribution': row['attribution'],
                        'license_url': 'https://creativecommons.org/licenses/by-sa/4.0/',
                        'changes': '根据本库古代原文逐篇独立整理；逐段译文与字词注释经过结构和定位检查，待人工校订。',
                        'generated_file_sha256': fingerprint}
            insert(db, 'source_document', id=docid, source_id=source_id, title=row['title']+' · Codex 阅读稿',
                   url=None, external_id=file.name, version=fingerprint, license_note=row['license'],
                   rights_status='open_license', capture_kind='codex_generated_json', snapshot_complete=1,
                   checked_on=provenance['generated_at'][:10], metadata_json=encode(metadata))
            insert(db, 'citation', id=citation, source_document_id=docid,
                   locator=f"{provenance['provider']} / {provenance['model']}；提示词 {provenance['prompt_version']}；逐篇独立整理，非第三方译注转载。",
                   retrieved_at=provenance['generated_at'])
            rid = stable_id('codex-reading-record', row['work_id'], fingerprint)
            insert(db, 'source_record', id=rid, batch_id=batch, source_id=source_id, source_document_id=docid,
                   source_revision=provenance['prompt_version'], record_key=row['work_id'], payload=raw,
                   sha256=digest(raw.encode()), byte_size=len(raw.encode()), parse_status='valid')
            insert(db, 'import_batch_record', batch_id=batch, source_record_id=rid, action='captured')
            for number, item in enumerate(items):
                tid = stable_id('codex-reading-item', row['work_id'], str(number))
                insert(db, 'teaching_content', id=tid, work_version_id=row['version_id'], kind=item['kind'],
                       term=item.get('term'), content=item['content'], method=row['method'], revision=1, status='draft')
                for sequence, anchor in enumerate(item['anchors']):
                    insert(db, 'teaching_anchor', teaching_content_id=tid, work_version_id=row['version_id'], sequence=sequence, **anchor)
                insert(db, 'teaching_evidence', teaching_content_id=tid, citation_id=citation,
                       note='Codex 独立整理；CC BY-SA 4.0；古代原文出处保存在生成溯源记录中。')
            insert(db, 'work_source_mapping', source_record_id=rid, work_id=row['work_id'],
                   work_version_id=row['version_id'], mapping_status='codex_reading_supplement')
            insert(db, 'imported_package', source_id=source_id, applied_batch_id=batch, fingerprint=fingerprint)
            db.execute("UPDATE import_batch SET status='applied',summary=?,finished_at=CURRENT_TIMESTAMP WHERE id=?", (encode({'items_added': len(items)}), batch))
            result['works_updated'] += 1
            result['items_added'] += len(items)
        assert_preserved(db, before)
        teaching_after = {r['id']: encode(dict(r)) for r in db.execute('SELECT * FROM teaching_content')}
        if any(teaching_after.get(k) != v for k, v in teaching_before.items()):
            raise ValueError('Existing reading content changed')
        db.check_constraints()
        db.rollback() if dry_run else db.commit()
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--directory', type=Path, default=DIRECTORY)
    args = parser.parse_args()
    print(json.dumps(import_codex_readings(directory=args.directory, dry_run=args.dry_run), ensure_ascii=False))
