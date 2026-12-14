"""Append two source-checked anthology passages without assigning individual authors."""
import argparse
import json

from .db import PROJECT_ROOT
from .guwen_collective_priority import add_sources
from .importer import digest
from .priority_one import plain, prepare
from .remaining_priority import import_remaining

FILE = PROJECT_ROOT / 'data/editorial/guwen-remaining-two/curated.json'
SOURCE = 'curated:guwen-remaining-two:2026-10-28'
PREFIX = 'guwen-remaining-two-source'
SCOPES = {
    45: ('申胥谏许越成', '国语', '國語/卷19', 2418459),
    49: ('郑伯克段于鄢·谷梁传', '谷梁传', '春秋穀梁傳/隱公', 1999666),
}


def preflight(db, data):
    if data['people'] or len(data['works']) != 2 or {w['entry_no'] for w in data['works']} != set(SCOPES):
        raise ValueError('Unexpected scope')
    for row in data['works']:
        title, book, page, rev = SCOPES[row['entry_no']]
        if row['title'] != title or row['author'] != f'《{book}》选文' or not row['collective'] or row['kind'] != 'prose':
            raise ValueError('Unexpected attribution or title: ' + row['title'])
        source, original = row['source'], row['original_source']
        if (source['page'] != '古文觀止/卷3' or source['revision'] != 8733746
                or source['anthology_revision'] != 2620091
                or source['html_sha256'] != '7a064b2acca59acd5a94170d61247866668103b8f455bb498ddc05c72cf3dd5d'
                or book not in source['source_header'] or original['page'] != page or original['revision'] != rev):
            raise ValueError('Unexpected source: ' + title)
        for ref in (source, original):
            if ref['url'] != f"https://zh.wikisource.org/w/index.php?oldid={ref['revision']}" or len(ref['html_sha256']) != 64:
                raise ValueError('Unpinned source: ' + title)
        if digest('\n'.join(row['body']).encode()) != source['body_sha256']:
            raise ValueError('Text checksum mismatch: ' + title)
        if any(x in '\n'.join(row['body']) for x in ['〈', '〉', '主页面：', '姊妹计划']):
            raise ValueError('Source annotation mixed into text: ' + title)
    ids, people, selected, decisions = prepare(db, data)
    if ids or people:
        raise ValueError('Unexpected named author')
    existing = list(db.execute('''SELECT w.display_title,v.display_text FROM work w
        JOIN work_version v ON v.id=w.preferred_version_id'''))
    for _, row in selected:
        names = {plain(n) for n in [row['title'], *row['aliases']]}
        for old in existing:
            if plain(old['display_title']) not in names:
                continue
            if (row['entry_no'] == 49 and plain(old['display_title']) == plain('郑伯克段于鄢')
                    and plain(old['display_text']).startswith(plain('初郑武公娶于申'))):
                continue
            raise ValueError('Title or alias requires duplicate review: ' + row['title'])
    selected = [(wid.replace('P1-', 'GW2-', 1), row) for wid, row in selected]
    for decision in decisions:
        if decision['state'] == 'selected':
            decision['work_id'] = decision['work_id'].replace('P1-', 'GW2-', 1)
    return ids, people, selected, decisions


def import_guwen_two(path=None, *, file=FILE, dry_run=False):
    return import_remaining(path, file=file, dry_run=dry_run, source=SOURCE, prefix=PREFIX,
                            preflight_fn=preflight, package_hook=add_sources)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(import_guwen_two(dry_run=args.dry_run), ensure_ascii=False, indent=2))
