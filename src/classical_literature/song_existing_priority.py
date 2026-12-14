"""Append the 25 missing anthology lyrics for already existing authors."""
import argparse
import json

from .db import PROJECT_ROOT
from .importer import stable_id
from .priority_one import plain, prepare
from .remaining_priority import import_remaining

FILE = PROJECT_ROOT / 'data/editorial/song-existing-priority/curated.json'
SOURCE = 'curated:song-existing-priority:2026-10-28'
PREFIX = 'song-existing-priority-source'
REVISION = 11128508
SOURCE_HASH = '944db3bd4dd6991e396ebc38f6d9824ce0262ffaa63f9d58b073fb95666bd85e'
ENTRIES = {20, 28, 49, 50, 52, 53, 54, 56, 57, 58, 59, 60, 61, 62, 95, *range(120, 130)}


def preflight(db, data):
    if data['people'] or {w['entry_no'] for w in data['works']} != ENTRIES or len(data['works']) != 25:
        raise ValueError('Unexpected scope')
    for row in data['works']:
        ref = row['source']
        if row['kind'] != 'ci' or row['collective']:
            raise ValueError('Unexpected work kind: ' + row['title'])
        if (ref['revision'] != REVISION or ref['url'] != f'https://zh.wikisource.org/w/index.php?oldid={REVISION}'
                or ref['html_sha256'] != SOURCE_HASH):
            raise ValueError('Source revision mismatch: ' + row['title'])
        if plain(row['author']) not in plain(ref['source_header']):
            raise ValueError('Source attribution mismatch: ' + row['title'])
        if plain(row['incipit']) not in plain('\n'.join(row['body'])):
            raise ValueError('Source incipit mismatch: ' + row['title'])
        disputed = row['entry_no'] in {20, 28}
        if disputed != (row.get('authorship_certainty') == 'disputed'):
            raise ValueError('Attribution dispute not recorded: ' + row['title'])
        if disputed:
            alternate = row.get('alternate_source', {})
            if (alternate.get('url') != 'https://www.shidianguji.com/zh/book/HY0965/chapter/1kobd4e0mz66i'
                    or alternate.get('html_sha256') != '5636efe584cbcb74eb160752aa08144a8c8f46d113af4c6afdeeba8757c26562'
                    or '冯延巳' not in alternate.get('excerpt', '')):
                raise ValueError('Missing alternative attribution source: ' + row['title'])
    ids, people, selected, decisions = prepare(db, data)
    if people:
        raise ValueError('Unexpected new author')
    for name, pid in ids.items():
        found = db.execute('SELECT p.id FROM person p JOIN author_profile a ON a.person_id=p.id WHERE p.display_name=?',
                           (name,)).fetchall()
        if len(found) != 1 or found[0][0] != pid:
            raise ValueError('Existing author identity mismatch: ' + name)
    selected = [(wid.replace('P1-', 'S25-', 1), row) for wid, row in selected]
    for decision in decisions:
        if decision['state'] == 'selected':
            decision['work_id'] = decision['work_id'].replace('P1-', 'S25-', 1)
    return ids, people, selected, decisions


def add_alternate_sources(package, selected, data):
    for wid, row in selected:
        if 'alternate_source' not in row:
            continue
        ref = row['alternate_source']
        sid = stable_id(PREFIX, 'alternate:' + wid)
        package['sources.json']['sources'].append({
            'id': sid, 'title': ref['page'], 'url': ref['url'], 'version': ref['revision'],
            'locator': ref['locator'], 'capture_kind': 'attribution_reference', 'snapshot_complete': False,
            'checked_on': data['checked_on'], 'usage_note': '此来源与选本作者署名有异，保留供复核。',
            'html_sha256': ref['html_sha256'], 'evidence_excerpt': ref['excerpt']})
        package[wid + '.json']['version']['supporting_source_ids'].append(sid)


def mark_disputed(db, selected):
    for wid, row in selected:
        if row.get('authorship_certainty') == 'disputed':
            db.execute("UPDATE work_authorship SET certainty='disputed' WHERE work_id=?", (wid,))


def import_song_existing(path=None, *, file=FILE, dry_run=False):
    return import_remaining(path, file=file, dry_run=dry_run, source=SOURCE, prefix=PREFIX,
                            preflight_fn=preflight, package_hook=add_alternate_sources, works_hook=mark_disputed)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(import_song_existing(dry_run=args.dry_run), ensure_ascii=False, indent=2))
