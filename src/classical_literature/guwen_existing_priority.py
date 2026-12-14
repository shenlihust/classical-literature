"""Append source-checked Guwen Guanzhi selections for existing authors."""
import argparse
import json

from .db import PROJECT_ROOT
from .importer import stable_id
from .priority_one import plain, prepare
from .remaining_priority import import_remaining

FILE = PROJECT_ROOT / 'data/editorial/guwen-existing-priority/curated.json'
SOURCE = 'curated:guwen-existing-priority:2026-10-28'
PREFIX = 'guwen-existing-priority-source'
ENTRIES = {74, 75, 76, 77, 78, 79, 80, 81, 83, 84, 85, 86, 87, 207}


def preflight(db, data):
    if data['people'] or len(data['works']) != 14 or {w['entry_no'] for w in data['works']} != ENTRIES:
        raise ValueError('Unexpected scope')
    for row in data['works']:
        no = row['entry_no']
        if row['collective'] or row['kind'] != 'prose' or row['author'] != ('刘基' if no == 207 else '司马迁'):
            raise ValueError('Unexpected attribution: ' + row['title'])
        for ref in [row['source'], row['original_source'], row['attribution_source']]:
            if not isinstance(ref['revision'], int) or ref['url'] != f"https://zh.wikisource.org/w/index.php?oldid={ref['revision']}":
                raise ValueError('Unpinned source: ' + row['title'])
            if len(ref['html_sha256']) != 64:
                raise ValueError('Missing source checksum: ' + row['title'])
        ref = row['source']
        if ref['anthology_revision'] != 2620091 or ref['revision'] != (1026006 if no == 207 else 2531758):
            raise ValueError('Unexpected source edition: ' + row['title'])
        if no == 207:
            if ('閟极则达' not in ''.join(row['body']) or '壅极则通' not in ''.join(row['body'])
                    or row['original_source']['revision'] != 5978504):
                raise ValueError('Incomplete underlying text: ' + row['title'])
        elif '史记' not in ref['source_header']:
            raise ValueError('Anthology attribution missing: ' + row['title'])
        if plain(row['author']) not in plain(row['attribution_source']['excerpt']):
            raise ValueError('Author evidence missing: ' + row['title'])
        if any(x in '\n'.join(row['body']) for x in ['〈', '〉', '主页面：', '姊妹计划']):
            raise ValueError('Source annotation mixed into text: ' + row['title'])
    ids, people, selected, decisions = prepare(db, data)
    if people:
        raise ValueError('Unexpected new author')
    for name, pid in ids.items():
        rows = db.execute('SELECT p.id FROM person p JOIN author_profile a ON a.person_id=p.id WHERE p.display_name=?',
                          (name,)).fetchall()
        if len(rows) != 1 or rows[0][0] != pid:
            raise ValueError('Existing author identity mismatch: ' + name)
    selected = [(wid.replace('P1-', 'GW14-', 1), row) for wid, row in selected]
    for decision in decisions:
        if decision['state'] == 'selected':
            decision['work_id'] = decision['work_id'].replace('P1-', 'GW14-', 1)
    return ids, people, selected, decisions


def add_sources(package, selected, data):
    for wid, row in selected:
        for key, capture in [('original_source', 'original_text_reference'), ('attribution_source', 'attribution_reference')]:
            ref = row[key]
            sid = stable_id(PREFIX, key + ':' + wid)
            package['sources.json']['sources'].append({
                'id': sid, 'title': ref['page'], 'url': ref['url'], 'version': str(ref['revision']),
                'locator': ref['locator'], 'capture_kind': capture, 'snapshot_complete': False,
                'checked_on': data['checked_on'], 'usage_note': '对应原典与传统署名交叉核对。',
                'html_sha256': ref['html_sha256'], 'evidence_excerpt': ref['excerpt']})
            package[wid + '.json']['version']['supporting_source_ids'].append(sid)


def mark_traditional_attribution(db, selected):
    for wid, row in selected:
        if row['author'] == '司马迁':
            db.execute("UPDATE work_authorship SET certainty='traditional_attribution' WHERE work_id=?", (wid,))


def import_guwen_existing(path=None, *, file=FILE, dry_run=False):
    return import_remaining(path, file=file, dry_run=dry_run, source=SOURCE, prefix=PREFIX,
                            preflight_fn=preflight, package_hook=add_sources, works_hook=mark_traditional_attribution)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(import_guwen_existing(dry_run=args.dry_run), ensure_ascii=False, indent=2))
