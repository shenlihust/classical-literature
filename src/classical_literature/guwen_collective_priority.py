"""Append selected classical-book passages without inventing individual authors."""
import argparse
import json

from .db import PROJECT_ROOT
from .importer import digest, stable_id
from .priority_one import plain, prepare
from .remaining_priority import import_remaining

FILE = PROJECT_ROOT / 'data/editorial/guwen-collective-priority/curated.json'
SOURCE = 'curated:guwen-collective-priority:2026-10-28'
PREFIX = 'guwen-collective-priority-source'
ENTRIES = set(range(35, 45)) | set(range(46, 49)) | set(range(50, 57))


def preflight(db, data):
    if data['people'] or len(data['works']) != 20 or {w['entry_no'] for w in data['works']} != ENTRIES:
        raise ValueError('Unexpected scope')
    for row in data['works']:
        no = row['entry_no']
        book = '国语' if no <= 44 else '公羊传' if no <= 48 else '谷梁传' if no == 50 else '礼记'
        if not row['collective'] or row['kind'] != 'prose' or row['author'] != f'《{book}》选文':
            raise ValueError('Unexpected attribution: ' + row['title'])
        for ref in (row['source'], row['original_source']):
            if not isinstance(ref['revision'], int) or ref['url'] != f"https://zh.wikisource.org/w/index.php?oldid={ref['revision']}":
                raise ValueError('Unpinned source: ' + row['title'])
            if len(ref['html_sha256']) != 64:
                raise ValueError('Missing source checksum: ' + row['title'])
        if (row['source']['anthology_revision'] != 2620091
                or row['source']['page'] != '古文觀止/卷3' or row['source']['revision'] != 8733746
                or row['source']['html_sha256'] != '7a064b2acca59acd5a94170d61247866668103b8f455bb498ddc05c72cf3dd5d'
                or book not in row['source']['source_header']):
            raise ValueError('Unexpected anthology attribution: ' + row['title'])
        if digest('\n'.join(row['body']).encode()) != row['source']['body_sha256']:
            raise ValueError('Text checksum mismatch: ' + row['title'])
        if any(x in '\n'.join(row['body']) for x in ['〈', '〉', '主页面：', '姊妹计划']):
            raise ValueError('Source annotation mixed into text: ' + row['title'])
    ids, people, selected, decisions = prepare(db, data)
    if ids or people:
        raise ValueError('Unexpected named author')
    existing_titles = {plain(r[0]) for r in db.execute('SELECT display_title FROM work')}
    for _, row in selected:
        if any(plain(name) in existing_titles for name in [row['title'], *row['aliases']]):
            raise ValueError('Existing title or alias requires review: ' + row['title'])
    selected = [(wid.replace('P1-', 'GW20-', 1), row) for wid, row in selected]
    for decision in decisions:
        if decision['state'] == 'selected':
            decision['work_id'] = decision['work_id'].replace('P1-', 'GW20-', 1)
    return ids, people, selected, decisions


def add_sources(package, selected, data):
    for wid, row in selected:
        ref = row['original_source']
        sid = stable_id(PREFIX, 'original:' + wid)
        package['sources.json']['sources'].append({
            'id': sid, 'title': ref['page'], 'url': ref['url'], 'version': str(ref['revision']),
            'locator': ref['locator'], 'capture_kind': 'original_text_reference', 'snapshot_complete': False,
            'checked_on': data['checked_on'], 'usage_note': '对照原典章节；异文不混入选本底文。',
            'html_sha256': ref['html_sha256'], 'evidence_excerpt': ref['excerpt']})
        package[wid + '.json']['version']['supporting_source_ids'].append(sid)


def import_guwen_collective(path=None, *, file=FILE, dry_run=False):
    return import_remaining(path, file=file, dry_run=dry_run, source=SOURCE, prefix=PREFIX,
                            preflight_fn=preflight, package_hook=add_sources)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(import_guwen_collective(dry_run=args.dry_run), ensure_ascii=False, indent=2))
