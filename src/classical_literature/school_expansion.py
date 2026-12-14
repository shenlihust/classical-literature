"""课本与经典增量包：原文不覆盖、来源留痕、同包幂等、默认草稿。"""
from __future__ import annotations

import argparse
import csv
import json
import re
import uuid
from pathlib import Path

from .db import PROJECT_ROOT, check_schema, connect
from .dynasties import dynasty_group
from .importer import Normalizer, digest, encode, insert, stable_id

DIRECTORY = PROJECT_ROOT / "data/editorial/school-expansion"
SOURCE = "curated:school-classics:2026-10-25"
FILES = ("curated.json", "author-profiles.tsv", "mao-catalog.json")


def plain(text):
    return re.sub(r"[^\u3400-\u9fff]", "", text)


def title_key(title):
    return {"前赤壁赋": "赤壁赋", "望庐山瀑布·其二": "望庐山瀑布"}.get(title, title)


def snapshot(db):
    """对现有正文、版本、作者与人物记录逐行快照，供提交前后对照。"""
    return {table: {r["id"] if table != "author_profile" else r["person_id"]: encode(dict(r))
                    for r in db.execute(f"SELECT * FROM {table}")}
            for table in ("work", "work_version", "person", "author_profile")}


def assert_preserved(db, before):
    after = snapshot(db)
    for table, rows in before.items():
        for key, value in rows.items():
            if after[table].get(key) != value:
                raise ValueError(f"Existing row changed: {table}/{key}")


def build_package(db, directory, *, data=None, match_titles=True, work_prefix='SCH'):
    if data is None:
        data = json.loads((directory / "curated.json").read_text())
    mao = json.loads((directory / "mao-catalog.json").read_text())
    with (directory / "author-profiles.tsv").open() as stream:
        profiles = {r["name"]: r for r in csv.DictReader(stream, delimiter="\t")}
    existing_people = {}
    for r in db.execute("SELECT id,display_name FROM person"):
        if r["display_name"] in existing_people:
            raise ValueError("Ambiguous existing author: " + r["display_name"])
        existing_people[r["display_name"]] = r["id"]
    old_works = [dict(r) for r in db.execute("""SELECT w.id,w.display_title,v.display_text,
        string_agg(p.display_name,',') AS authors FROM work w
        JOIN work_version v ON v.id=w.preferred_version_id
        LEFT JOIN work_authorship a ON a.work_id=w.id AND a.role='author' LEFT JOIN person p ON p.id=a.person_id
        GROUP BY w.id,v.display_text""")]
    sources, people, selected, matched = [], [], [], {}
    for row in data["works"]:
        prior = [w for w in old_works if row["author"] in (w["authors"] or '').split(',') and
                 ((match_titles and title_key(w["display_title"]) == title_key(row["title"])) or
                  plain(w["display_text"]) == plain(''.join(row["body"])))]
        if len(prior) > 1:
            raise ValueError("Ambiguous work match: " + row["title"])
        if prior:
            matched[row["key"]] = prior[0]["id"]
        else:
            selected.append(row)

    def source(key, title, url, locator, note):
        sid = stable_id("school-source", key)
        sources.append({"id": sid, "title": title, "url": url, "locator": locator,
                        "capture_kind": "original_text_reference", "snapshot_complete": False,
                        "checked_on": "2026-10-25", "usage_note": note})
        return sid

    names = sorted({r['author'] for r in selected if not r['collective']} | {'毛泽东'})
    ids = dict(existing_people)
    for name in names:
        if name in ids:
            continue
        if name not in profiles:
            raise ValueError("Missing author profile: " + name)
        p = profiles[name]
        rows = [r for r in selected if r['author'] == name]
        url = rows[0]['source_url'] if rows else 'https://www.cppcc.gov.cn/2011/06/27/ARTI1309159125046101.shtml'
        sid = source('author:'+name, name+'·作者资料参考', url, name,
                     '作者简介为独立整理草稿，非复制第三方简介；生卒和署名待人工复核。')
        pid = stable_id('school-author', name)
        ids[name] = pid

        def date(value):
            if not value:
                return None
            year = int(value)
            return {'year_min': year if year > 0 else year+1, 'year_max': year if year > 0 else year+1,
                    'precision': 'year', 'certainty': 'year_only', 'source_id': sid,
                    'original_text': str(year) if year > 0 else f'公元前{-year}年'}

        people.append({'id': pid, 'name': name, 'dynasty': p['dynasty'], 'birth': date(p['birth']),
                       'death': date(p['death']), 'status': 'draft', 'identity_match': 'editorial_identity',
                       'review_note': '新增作者草稿，保留署名和年代不确定性说明。', 'revision': 1,
                       'source_ids': [sid], 'proofreading': {'status': 'ai_reviewed', 'human_review': False},
                       'author_profile': {'biography': p['biography'].replace('\\n', '\n'),
                                          'style_note': p['style'], 'style_method': 'ai_original_summary',
                                          'courtesy_name': p['courtesy'], 'representative_work_ids': []}})
    package = {'sources.json': {'sources': sources}, 'source-texts.private.json': {'records': []},
               'people.json': {'persons': people}}
    work_ids, metadata = [], {}
    for row in selected:
        wid = work_prefix + '-' + row['key']
        vid = wid + ':v1'
        sid = source(wid, row['title']+'·原文底本', row['source_url'],
                     row['title'] + (f"；记录索引 {row['source_index']}" if 'source_index' in row else ''),
                     '仅采用公版原文，不复制现代翻译、注释、赏析；保留异文与校读说明。')
        body = row['body']
        if not body or any(not s.strip() for s in body):
            raise ValueError('Empty body: '+row['title'])
        if row['author'] == '毛泽东':
            raise ValueError('Protected modern text must not enter this package')
        segments = [{'id': wid+':title', 'version_id': vid, 'parent_id': None, 'kind': 'title',
                     'ordinal': 0, 'text': row['title']}]
        for i, text in enumerate(body, 1):
            parent = f'{wid}:p{i}'
            segments.extend([{'id': parent, 'version_id': vid, 'parent_id': None, 'kind': 'paragraph', 'ordinal': i, 'text': text},
                             {'id': parent+':s1', 'version_id': vid, 'parent_id': parent, 'kind': 'sentence', 'ordinal': 0, 'text': text}])
        hint = row.get('kind_hint')
        kind = 'ci' if hint == '词' else 'prose' if hint in {'文', '文言文'} else 'poem'
        if hint is None:
            kind = 'prose' if len(''.join(body)) > 150 and '序' in row['title'] else 'poem'
        form = row.get('form_hint') or ('散曲' if hint == '曲' else None)
        package[wid+'.json'] = {'title': row['title'], 'kind': kind, 'form': form, 'tune': None,
            'composition_date': None, 'status': 'draft', 'revision': 1, 'script': 'Hans',
            'author_ids': [] if row['collective'] else [ids[row['author']]],
            'version': {'id': vid, 'primary_source_id': sid, 'supporting_source_ids': [],
                        'label': '课本与经典扩充草稿', 'display_text': '\n'.join(body),
                        'transform_note': row['editorial_note'], 'review_status': 'ai_reviewed'},
            'proofreading': {'status': 'ai_reviewed', 'reviewer_kind': 'ai', 'reviewed_on': '2026-10-25',
                             'scope': ['正文结构', '重复篇目', '选章范围', '作者署名'],
                             'notes': [row['editorial_note'], '尚未人工终审，不代表逐字教材认证。'],
                             'publication_status': 'draft', 'source_ids': [sid]},
            'segments': segments, 'pronunciations': [], 'teaching': []}
        work_ids.append(wid)
        metadata[wid] = {'dynasty': dynasty_group(row['dynasty']), 'attribution': row['author']}
        matched[row['key']] = wid
    for p in people:
        p['author_profile']['representative_work_ids'] = [wid for wid in work_ids if p['id'] in package[wid+'.json']['author_ids']][:3]
    mao_sid = source('mao-catalog', mao['title']+'·1996年版目录', mao['source_url'],
                     '正编42首、副编25首；组诗分首共67条', mao['scope_note'])
    return package, work_ids, metadata, matched, (ids['毛泽东'], mao_sid, mao)


def import_school(path=None, directory=DIRECTORY, *, dry_run=False):
    directory = Path(directory)
    fingerprint = digest(encode([(name, digest((directory/name).read_bytes())) for name in FILES]).encode())
    with connect(path) as db:
        check_schema(db)
        db.begin_import()
        current = db.execute('SELECT fingerprint FROM imported_package WHERE source_id=?', (SOURCE,)).fetchone()
        if current:
            if current['fingerprint'] != fingerprint:
                raise ValueError('Expansion source changed; existing immutable versions require an explicit new package.')
            return {'status': 'reused', 'canonical_rows_changed': 0}
        before = snapshot(db)
        package, work_ids, metadata, matched, (mao_pid, mao_sid, mao) = build_package(db, directory)
        batch = str(uuid.uuid4())
        insert(db, 'source', id=SOURCE, name='课本与常见经典扩充包', source_kind='editorial_package',
               access_method='local_files', usage_note='仅草稿；追加导入，不覆盖原有正文和作者资料。')
        insert(db, 'import_batch', id=batch, source_id=SOURCE, source_revision='v1', status='running')
        records = {}
        for name, payload in package.items():
            value = encode(payload)
            rid = stable_id('school-record', name, digest(value.encode()))
            insert(db, 'source_record', id=rid, batch_id=batch, source_id=SOURCE, source_revision='v1',
                   record_key=name, payload=value, sha256=digest(value.encode()), byte_size=len(value.encode()), parse_status='valid')
            insert(db, 'import_batch_record', batch_id=batch, source_record_id=rid, action='captured')
            records[name] = rid
        normalizer = Normalizer(db, package, records, work_ids=work_ids, package_source=SOURCE)
        normalizer.sources_and_texts()
        normalizer.persons()
        normalizer.works()
        for wid, values in metadata.items():
            for dimension, name in values.items():
                tid = stable_id(dimension, name)
                db.execute('INSERT INTO taxonomy_term(id,dimension,name,aliases,applicable_kinds,definition) VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING',
                           (tid, dimension, name, '', 'poem,ci,prose', '作品年代/署名；不以故事人物生活年代代替成文年代。'))
                insert(db, 'work_term', work_id=wid, term_id=tid, origin='editorial', review_status='ai_reviewed')
        if len(mao['entries']) != 67 or sorted(r['ordinal'] for r in mao['entries']) != list(range(1, 68)):
            raise ValueError('Mao 1996 edition catalog must contain exactly 67 ordered entries')
        for entry in mao['entries']:
            insert(db, 'author_catalog_entry', id=f"mao-1996:{entry['ordinal']:02}", person_id=mao_pid,
                   source_document_id=mao_sid, ordinal=entry['ordinal'], title=entry['title'],
                   source_title=entry['source_title'], section=entry['section'],
                   editorial_note=entry['editorial_note'], text_state='awaiting_user_text', status='draft')
        # Validate actual stored text and mandatory segment tree before committing.
        for wid in work_ids:
            expected = package[wid+'.json']['version']['display_text']
            actual = db.execute('SELECT display_text FROM work_version WHERE id=?', (wid+':v1',)).fetchone()[0]
            rebuilt = '\n'.join(r[0] for r in db.execute("SELECT text FROM segment WHERE work_version_id=? AND kind='paragraph' ORDER BY ordinal", (wid+':v1',)))
            if actual != expected or actual != rebuilt:
                raise ValueError('Text roundtrip mismatch: '+wid)
        assert_preserved(db, before)
        summary = {'status': 'dry_run' if dry_run else 'applied', 'added_works': len(work_ids),
                   'added_authors': len(package['people.json']['persons']), 'catalog_entries': 67,
                   'reused_existing_works': len(matched)-len(work_ids), 'existing_rows_preserved': True,
                   'candidate_to_work': matched}
        insert(db, 'imported_package', source_id=SOURCE, applied_batch_id=batch, fingerprint=fingerprint)
        db.execute("UPDATE import_batch SET status='applied',summary=?,finished_at=CURRENT_TIMESTAMP WHERE id=?", (encode(summary), batch))
        db.check_constraints()
        if dry_run:
            db.rollback()
        else:
            db.commit()
        return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(import_school(dry_run=args.dry_run), ensure_ascii=False, indent=2))
