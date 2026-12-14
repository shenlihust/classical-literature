"""追加逐篇独立整理的译注与赏析；校验正文定位并保留现有阅读材料。"""
import argparse
import json
import re
import uuid
from pathlib import Path

from .db import PROJECT_ROOT, connect
from .importer import digest, encode, insert, stable_id
from .school_expansion import assert_preserved, snapshot

DIRECTORY = PROJECT_ROOT/'data/editorial/reading-expansion/reviewed'


def normalize(value):
    return re.sub(r'[^\u3400-\u9fff]', '', value)


def resolve_work(db, row):
    records = list(db.execute("""SELECT w.id,w.display_title,v.id AS version_id,v.display_text
        FROM work w JOIN work_version v ON v.id=w.preferred_version_id
        WHERE EXISTS (SELECT 1 FROM work_authorship a JOIN person p ON p.id=a.person_id
                      WHERE a.work_id=w.id AND a.role='author' AND p.display_name=?)
        OR (?='佚名' AND NOT EXISTS (SELECT 1 FROM work_authorship a WHERE a.work_id=w.id AND a.role='author'))""", (row['author'], row['author'])))
    matches = [w for w in records if normalize(w['display_title']) == normalize(row['title']) and
               normalize(w['display_text']).startswith(normalize(row['incipit']))]
    if len(matches) != 1:
        raise ValueError(f"Work match is not unique: {row['author']}/{row['title']} ({len(matches)})")
    return dict(matches[0])


def build_items(db, work, row):
    segments = [dict(r) for r in db.execute("SELECT id,text,ordinal,parent_segment_id FROM segment WHERE work_version_id=? AND kind='sentence' ORDER BY ordinal,id", (work['version_id'],))]
    roots = [dict(r) for r in db.execute("SELECT id,text,ordinal FROM segment WHERE work_version_id=? AND kind='paragraph' ORDER BY ordinal", (work['version_id'],))]
    segments.sort(key=lambda s: (next(r['ordinal'] for r in roots if r['id'] == s['parent_segment_id']), s['ordinal']))
    all_anchors = [{'segment_id': s['id'], 'start_offset': 0, 'end_offset': len(s['text'])} for s in segments]
    items = []
    if row.get('translation'):
        items.append({'kind': 'translation', 'content': row['translation'], 'anchors': all_anchors})
    if row.get('translation_lines'):
        if row.get('translation') or len(row['translation_lines']) != len(roots):
            raise ValueError('Translation/paragraph count mismatch: '+row['title'])
        for root, translation in zip(roots, row['translation_lines']):
            items.append({'kind': 'translation', 'content': translation, 'anchors': [
                a for a in all_anchors if any(s['id'] == a['segment_id'] and s['parent_segment_id'] == root['id'] for s in segments)]})
    for note in row.get('annotations', []):
        term, content = note['term'], note['content']
        anchors = []
        for s in segments:
            start = 0
            while (start := s['text'].find(term, start)) != -1:
                anchors.append({'segment_id': s['id'], 'start_offset': start, 'end_offset': start+len(term)})
                start += len(term)
        if not anchors:
            raise ValueError(f"Annotation not in original: {row['title']}/{term}")
        items.append({'kind': 'annotation', 'term': term, 'content': content, 'anchors': anchors})
    for kind in ('background', 'appreciation', 'guide'):
        if row.get(kind):
            items.append({'kind': kind, 'content': row[kind], 'anchors': all_anchors})
    for item in items:
        if not item['content'].strip() or not item['anchors']:
            raise ValueError('Empty reading item: '+row['title'])
    return items


def import_reading(path=None, *, directory=DIRECTORY, dry_run=False):
    files = sorted(Path(directory).glob('*.json'))
    if not files:
        raise ValueError('No reviewed reading files')
    with connect(path) as db:
        db.begin_import()
        before = snapshot(db)
        summary = {'status': 'dry_run' if dry_run else 'applied', 'works_updated': 0, 'items_added': 0,
                   'packages_reused': 0, 'existing_rows_preserved': True}
        for file in files:
            source_id = 'editorial:reading-expansion:'+file.stem
            fingerprint = digest(file.read_bytes())
            old = db.execute('SELECT fingerprint FROM imported_package WHERE source_id=?', (source_id,)).fetchone()
            if old:
                if old['fingerprint'] != fingerprint:
                    raise ValueError('Previously imported reading file changed: '+file.name)
                summary['packages_reused'] += 1
                continue
            data = json.loads(file.read_text())
            if data['method'] != 'ai_original_reading':
                raise ValueError('Unexpected reading source method')
            batch = str(uuid.uuid4())
            insert(db, 'source', id=source_id, name=data['title'], source_kind='editorial_package',
                   access_method='local_files', usage_note='AI逐篇独立整理；古代原文为理解依据，非复制第三方现代译注；待人工终审。')
            insert(db, 'import_batch', id=batch, source_id=source_id, source_revision='v1', status='running')
            touched = set()
            for row in data['works']:
                work = resolve_work(db, row)
                if work['id'] in touched:
                    raise ValueError('Duplicate reading work: '+row['title'])
                touched.add(work['id'])
                existing_kinds = {r[0] for r in db.execute('SELECT DISTINCT kind FROM teaching_content WHERE work_version_id=?', (work['version_id'],))}
                items = build_items(db, work, row)
                if any(i['kind'] in existing_kinds for i in items):
                    raise ValueError('Reading type already exists; explicit revision required: '+row['title'])
                payload = encode(row)
                rid = stable_id('reading-record', source_id, work['id'], fingerprint)
                insert(db, 'source_record', id=rid, batch_id=batch, source_id=source_id, source_revision='v1',
                       record_key=work['id'], payload=payload, sha256=digest(payload.encode()), byte_size=len(payload.encode()), parse_status='valid')
                insert(db, 'import_batch_record', batch_id=batch, source_record_id=rid, action='captured')
                citations = [r[0] for r in db.execute('SELECT DISTINCT citation_id FROM work_version_source WHERE work_version_id=?', (work['version_id'],))]
                for number, item in enumerate(items):
                    tid = stable_id('reading-item', source_id, work['id'], str(number))
                    insert(db, 'teaching_content', id=tid, work_version_id=work['version_id'], kind=item['kind'],
                           term=item.get('term'), content=item['content'], method=data['method'], revision=1, status='draft')
                    for sequence, a in enumerate(item['anchors']):
                        insert(db, 'teaching_anchor', teaching_content_id=tid, work_version_id=work['version_id'], sequence=sequence, **a)
                    for citation in citations:
                        insert(db, 'teaching_evidence', teaching_content_id=tid, citation_id=citation,
                               note='古代原文为理解依据；现代译注赏析由AI独立整理，不是此网站原有译注。')
                insert(db, 'work_source_mapping', source_record_id=rid, work_id=work['id'],
                       work_version_id=work['version_id'], mapping_status='reading_supplement')
                summary['items_added'] += len(items)
            summary['works_updated'] += len(touched)
            insert(db, 'imported_package', source_id=source_id, applied_batch_id=batch, fingerprint=fingerprint)
            db.execute("UPDATE import_batch SET status='applied',summary=?,finished_at=CURRENT_TIMESTAMP WHERE id=?", (encode({'works_updated': len(touched)}), batch))
        assert_preserved(db, before)
        db.check_constraints()
        db.rollback() if dry_run else db.commit()
        return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    print(json.dumps(import_reading(dry_run=parser.parse_args().dry_run), ensure_ascii=False))
