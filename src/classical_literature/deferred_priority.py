"""Append the eight source-checked deferred second-priority drafts."""
import argparse
import json

from .db import PROJECT_ROOT
from .priority_one import plain, prepare
from .remaining_priority import import_remaining

FILE = PROJECT_ROOT / 'data/editorial/deferred-priority-two/curated.json'
SOURCE = 'curated:deferred-priority-two:2026-10-28'
PREFIX = 'deferred-priority-source'


def preflight(db, data):
    people = {p['name']: p for p in data['people']}
    if len(people) != len(data['people']):
        raise ValueError('Duplicate person')
    for row in data['works']:
        if row['collective'] or row['kind'] not in {'poem', 'ci', 'prose'}:
            raise ValueError('Unsupported work: ' + row['title'])
        ref = row['source']
        if not ref['url'].startswith('https://') or len(ref['html_sha256']) != 64:
            raise ValueError('Source snapshot missing: ' + row['title'])
        if isinstance(ref['revision'], int):
            if ref['url'] != f"https://zh.wikisource.org/w/index.php?oldid={ref['revision']}":
                raise ValueError('Source revision mismatch: ' + row['title'])
        elif ref['revision'] != 'snapshot-' + data['checked_on']:
            raise ValueError('Source snapshot date mismatch: ' + row['title'])
        names = [row['author'], *people[row['author']]['aliases']]
        if not any(plain(n) in plain(ref['source_header']) for n in names):
            raise ValueError('Source attribution requires review: ' + row['title'])
    ids, new_people, selected, decisions = prepare(db, data)
    canonical = {r['id']: r['display_name'] for r in db.execute('SELECT id,display_name FROM person')}
    for name, pid in ids.items():
        if pid in canonical and canonical[pid] != name:
            raise ValueError('Alias identity needs review: ' + name)
    selected = [(wid.replace('P1-', 'D2-', 1), row) for wid, row in selected]
    for decision in decisions:
        if decision['state'] == 'selected':
            decision['work_id'] = decision['work_id'].replace('P1-', 'D2-', 1)
    return ids, new_people, selected, decisions


def import_deferred(path=None, *, file=FILE, dry_run=False):
    return import_remaining(path, file=file, dry_run=dry_run, source=SOURCE,
                            prefix=PREFIX, preflight_fn=preflight)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(import_deferred(dry_run=args.dry_run), ensure_ascii=False, indent=2))
