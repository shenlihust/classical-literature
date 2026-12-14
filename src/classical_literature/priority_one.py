"""第一优先级追加包：底本去重、非作者关系、草稿及旧数据保护。"""
import argparse
import difflib
import json
import unicodedata
import uuid
from pathlib import Path

from opencc import OpenCC

from .db import PROJECT_ROOT, check_schema, connect
from .dynasties import dynasty_group
from .importer import Normalizer, digest, encode, insert, stable_id
from .school_expansion import assert_preserved, snapshot

FILE = PROJECT_ROOT / 'data/editorial/priority-one/curated.json'
SOURCE = 'curated:priority-one:2026-10-28'
CC = OpenCC('t2s')
CONFUCIUS = stable_id('priority-person', '孔子')


def plain(value):
    return ''.join(c for c in CC.convert(value) if unicodedata.category(c).startswith(('L', 'N')))


def protect(db):
    tables = ['teaching_content', 'work_authorship', 'person_name', 'work_term',
              'person_work_relation', 'author_representative_work']
    rows = {t: {encode(dict(r)) for r in db.execute(f'SELECT * FROM {t}')} for t in tables}
    # 本批不修改拼音；数据库内聚合避免将几十万字位送入 Python。
    pronunciation = db.execute("""SELECT count(*),md5(string_agg(md5(row_to_json(t)::text),'' ORDER BY id))
        FROM pronunciation t""").fetchone()
    return snapshot(db), rows, tuple(pronunciation)


def verify_protected(db, before):
    core, rows, pronunciation = before
    assert_preserved(db, core)
    for table, old in rows.items():
        if not old <= {encode(dict(r)) for r in db.execute(f'SELECT * FROM {table}')}:
            raise ValueError('Existing row changed: ' + table)
    after = db.execute("""SELECT count(*),md5(string_agg(md5(row_to_json(t)::text),'' ORDER BY id))
        FROM pronunciation t""").fetchone()
    if tuple(after) != pronunciation:
        raise ValueError('Existing pronunciations changed')


def prepare(db, data):
    """构包前检查全库正文、身份别名和同题作品；不写数据库。"""
    people = {}
    for r in db.execute('SELECT p.id,p.display_name,n.name FROM person p LEFT JOIN person_name n ON n.person_id=p.id'):
        for name in [r['display_name'], r['name']]:
            if name:
                people.setdefault(plain(name), set()).add(r['id'])
    ids, new_people = {}, []
    for p in data['people']:
        matches = set().union(*(people.get(plain(name), set()) for name in [p['name'], *p['aliases']]))
        if len(matches) > 1:
            raise ValueError('Ambiguous person aliases: ' + p['name'])
        pid = next(iter(matches)) if matches else stable_id('priority-person', p['name'])
        ids[p['name']] = pid
        if not matches:
            new_people.append(p)
    old = [dict(r) for r in db.execute('''SELECT w.id,w.display_title,v.display_text,
        string_agg(p.display_name,',') AS authors FROM work w
        JOIN work_version v ON v.id=w.preferred_version_id
        LEFT JOIN work_authorship a ON a.work_id=w.id AND a.role='author' LEFT JOIN person p ON p.id=a.person_id
        GROUP BY w.id,v.display_text''')]
    seen = [(plain(r['display_text']), r) for r in old]
    decisions, selected = [], []
    for row in data['works']:
        if not row['collective'] and row['author'] not in ids:
            matches = people.get(plain(row['author']), set())
            if len(matches) != 1:
                raise ValueError('Missing or ambiguous author: ' + row['author'])
            ids[row['author']] = next(iter(matches))
        body = '\n'.join(row['body'])
        if digest(body.encode()) != row['source']['body_sha256'] or not body.strip():
            raise ValueError('Source body hash mismatch: ' + row['title'])
        if any(mark in body for mark in ['一作「', 'Public domain', '版权', '...','…']):
            raise ValueError('Source contains notes or incomplete text: ' + row['title'])
        text = plain(body)
        names = {plain(n) for n in [row['title'], *row['aliases']]}
        same = [r for prior, r in seen if prior == text]
        if len(same) > 1:
            raise ValueError('Ambiguous duplicate text: ' + row['title'])
        if same:
            if not row['collective'] and row['author'] not in (same[0]['authors'] or '').split(','):
                raise ValueError('Duplicate text has another attribution: ' + row['title'])
            decisions.append({'title': row['title'], 'state': 'reused', 'work_id': same[0]['id']})
            continue
        for prior, r in seen:
            same_author = row['author'] in (r['authors'] or '').split(',')
            if same_author and plain(r['display_title']) in names:
                raise ValueError('Same title with different text needs review: ' + row['title'])
            if min(len(prior), len(text)) >= 20 and (text in prior or prior in text):
                raise ValueError('Contained text needs review: ' + row['title'])
            if min(len(prior), len(text)) / max(len(prior), len(text)) > .88:
                if difflib.SequenceMatcher(None, prior, text, autojunk=False).ratio() >= .94:
                    raise ValueError('Possible variant needs review: ' + row['title'])
        wid = 'P1-' + digest(row['title'].encode())[:20]
        decisions.append({'title': row['title'], 'state': 'selected', 'work_id': wid})
        selected.append((wid, row))
        seen.append((text, {'id': wid, 'display_title': row['title'], 'authors': row['author']}))
    return ids, new_people, selected, decisions


def package_for(ids, people, selected, data, *, source_prefix='priority-source',
                version_label='第一优先级底本草稿'):
    sources = []
    package = {'sources.json': {'sources': sources}, 'source-texts.private.json': {'records': []},
               'people.json': {'persons': []}}

    def source(key, ref):
        sid = stable_id(source_prefix, key)
        sources.append({'id': sid, 'title': ref['page'], 'url': ref['url'],
                        'version': str(ref['revision']), 'locator': ref['locator'],
                        'capture_kind': 'original_text_reference', 'snapshot_complete': False,
                        'checked_on': data['checked_on'], 'usage_note': '仅采用古代原文；新增介绍独立整理，未复制现代译注。',
                        'html_sha256': ref['html_sha256'], 'body_sha256': ref.get('body_sha256'),
                        'source_header': ref.get('source_header'), 'variants': ref.get('variants', [])})
        return sid

    for p in people:
        pid = ids[p['name']]
        sid = source('person:' + p['name'], p['source'])

        def date(year):
            if year is None:
                return None
            converted = year if year > 0 else year + 1
            return {'year_min': converted, 'year_max': converted, 'precision': 'year',
                    'certainty': 'year_only', 'source_id': sid,
                    'original_text': str(year) if year > 0 else f'公元前{-year}年'}

        source_ids = [sid]
        for i, ref in enumerate(p.get('supporting_sources', [])):
            source_ids.append(source(f'person:{p["name"]}:support:{i}', ref))
        package['people.json']['persons'].append({
            'id': pid, 'name': p['name'], 'dynasty': p['dynasty'],
            'birth': date(p.get('birth')), 'death': date(p.get('death')),
            'status': 'draft', 'identity_match': 'editorial_identity', 'revision': 1,
            'review_note': '人物资料为草稿；生卒不以未核定年份填充。' + p.get('source_note', ''), 'source_ids': source_ids,
            'proofreading': {'status': 'ai_reviewed', 'human_review': False},
            'author_profile': {'biography': p['biography'], 'style_note': p['style'],
                               'style_method': 'ai_original_summary', 'representative_work_ids': []}
            if p['is_author'] else None})
    for wid, row in selected:
        vid = wid + ':v1'
        sid = source(wid, row['source'])
        segments = [{'id': wid + ':title', 'version_id': vid, 'parent_id': None,
                     'kind': 'title', 'ordinal': 0, 'text': row['title']}]
        for i, text in enumerate(row['body'], 1):
            parent = f'{wid}:p{i}'
            segments.extend([
                {'id': parent, 'version_id': vid, 'parent_id': None, 'kind': 'paragraph', 'ordinal': i, 'text': text},
                {'id': parent + ':s1', 'version_id': vid, 'parent_id': parent, 'kind': 'sentence', 'ordinal': 0, 'text': text}])
        package[wid + '.json'] = {
            'title': row['title'], 'kind': row['kind'], 'form': '散曲' if row['author'] == '白朴' else None,
            'tune': row['title'].split('·')[0] if row['kind'] == 'ci' else None,
            'composition_date': None, 'status': 'draft', 'revision': 1, 'script': 'Hans',
            'author_ids': [] if row['collective'] else [ids[row['author']]],
            'version': {'id': vid, 'primary_source_id': sid, 'supporting_source_ids': [],
                        'label': version_label, 'display_text': '\n'.join(row['body']),
                        'transform_note': row['note'], 'review_status': 'ai_reviewed'},
            'proofreading': {'status': 'ai_reviewed', 'reviewer_kind': 'ai', 'reviewed_on': data['checked_on'],
                             'scope': ['底本版本', '作者署名', '别名与重复', '首尾完整性'],
                             'notes': [row['note'], '未经人工终审。'], 'publication_status': 'draft', 'source_ids': [sid]},
            'segments': segments, 'pronunciations': [], 'teaching': []}
    for p in package['people.json']['persons']:
        if p['author_profile']:
            p['author_profile']['representative_work_ids'] = [wid for wid, row in selected if row['author'] == p['name']][:3]
    relation_source = (source('confucius-analects', data['confucius_relation_source'])
                       if 'confucius_relation_source' in data else None)
    return package, relation_source


def import_priority_one(path=None, *, file=FILE, dry_run=False):
    file = Path(file)
    data = json.loads(file.read_text())
    fingerprint = digest(file.read_bytes())
    with connect(path) as db:
        check_schema(db)
        if db.execute("SELECT to_regclass('person_work_relation')").fetchone()[0] is None:
            raise ValueError('Apply db/person-work-relation.sql to the confirmed database/schema first')
        db.begin_import()
        prior = db.execute('SELECT fingerprint FROM imported_package WHERE source_id=?', (SOURCE,)).fetchone()
        if prior:
            if prior['fingerprint'] != fingerprint:
                raise ValueError('Immutable priority-one package changed')
            return {'status': 'reused', 'canonical_rows_changed': 0}
        before = protect(db)
        ids, people, selected, decisions = prepare(db, data)
        package, relation_source = package_for(ids, people, selected, data)
        batch = str(uuid.uuid4())
        insert(db, 'source', id=SOURCE, name='第一优先级作者与代表作', source_kind='editorial_package',
               access_method='local_files', usage_note='固定底本、先去重、仅追加草稿。')
        insert(db, 'import_batch', id=batch, source_id=SOURCE, source_revision='v1', status='running')
        records = {}
        for name, payload in package.items():
            value = encode(payload)
            rid = stable_id('priority-record', name, digest(value.encode()))
            insert(db, 'source_record', id=rid, batch_id=batch, source_id=SOURCE, source_revision='v1',
                   record_key=name, payload=value, sha256=digest(value.encode()), byte_size=len(value.encode()), parse_status='valid')
            insert(db, 'import_batch_record', batch_id=batch, source_record_id=rid, action='captured')
            records[name] = rid
        normalizer = Normalizer(db, package, records, work_ids=[wid for wid, _ in selected], package_source=SOURCE)
        normalizer.sources_and_texts()
        normalizer.persons()
        normalizer.works()
        for p in people:
            sid = stable_id('priority-source', 'person:' + p['name'])
            for alias in p['aliases']:
                insert(db, 'person_name', id=stable_id('name', ids[p['name']], 'alias', alias),
                       person_id=ids[p['name']], name=alias, kind='alias', script='Hans', citation_id=normalizer.citation(sid))
            if not p['is_author']:
                insert(db, 'person_fact_evidence', id=ids[p['name']] + ':biography', person_id=ids[p['name']],
                       field_key='biography', value_text=encode(p['biography']), citation_id=normalizer.citation(sid),
                       stance='adopted', editor_note='人物介绍独立整理；不代表独著《论语》。')
        for wid, row in selected:
            for dimension, name in [('dynasty', dynasty_group(row['dynasty'])), ('attribution', row['author'])]:
                tid = stable_id(dimension, name)
                db.execute('INSERT INTO taxonomy_term(id,dimension,name,aliases,applicable_kinds,definition) VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING',
                           (tid, dimension, name, '', 'poem,ci,prose', '作品时代与传统署名'))
                insert(db, 'work_term', work_id=wid, term_id=tid, origin='editorial', review_status='ai_reviewed')
            stored = db.execute('SELECT display_text FROM work_version WHERE id=?', (wid + ':v1',)).fetchone()[0]
            rebuilt = '\n'.join(r[0] for r in db.execute("SELECT text FROM segment WHERE work_version_id=? AND kind='paragraph' ORDER BY ordinal", (wid + ':v1',)))
            if stored != rebuilt or stored != '\n'.join(row['body']):
                raise ValueError('Text roundtrip mismatch: ' + wid)
        confucius = ids['孔子']
        relations = []
        for wid in data['analects_work_ids']:
            row = db.execute('SELECT display_title FROM work WHERE id=?', (wid,)).fetchone()
            if row is None or not row[0].startswith('论语'):
                raise ValueError('Expected existing Analects work: ' + wid)
            insert(db, 'person_work_relation', person_id=confucius, work_id=wid, relation='recorded_teaching',
                   note='《论语》记录孔子及其弟子的言行，由弟子及后学编纂；此关系表示言行记录，不表示孔子独著。',
                   citation_id=normalizer.citation(relation_source), status='draft')
            relations.append(wid)
        if db.execute('SELECT count(*) FROM work_authorship WHERE person_id=?', (confucius,)).fetchone()[0]:
            raise ValueError('Confucius must not be treated as the author')
        verify_protected(db, before)
        summary = {'status': 'dry_run' if dry_run else 'applied', 'added_works': len(selected),
                   'added_authors': sum(p['is_author'] for p in people), 'added_people': len(people),
                   'confucius_relations': relations, 'decisions': decisions, 'existing_rows_preserved': True}
        insert(db, 'imported_package', source_id=SOURCE, applied_batch_id=batch, fingerprint=fingerprint)
        db.execute("UPDATE import_batch SET status='applied',summary=?,finished_at=CURRENT_TIMESTAMP WHERE id=?", (encode(summary), batch))
        db.check_constraints()
        db.rollback() if dry_run else db.commit()
        return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(import_priority_one(dry_run=args.dry_run), ensure_ascii=False, indent=2))
