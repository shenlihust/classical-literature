"""Append source-checked representative works for existing authors."""
import argparse
import difflib
import json

from .db import PROJECT_ROOT
from .importer import digest, stable_id
from .priority_one import plain, prepare
from .remaining_priority import import_remaining

FILE = PROJECT_ROOT / 'data/editorial/existing-author-priority/curated.json'
SOURCE = 'curated:existing-author-priority:2026-10-28'
PREFIX = 'existing-author-priority-source'
EXCERPT = 'REF-60dbf7bf0c25f5f5ade5'
EXCERPT_HASH = 'fa87be384d5f9e290bf263bc7589134844b4bf115713affd1e3d7812b61470c7'


def preflight(db, data):
    if data['people']:
        raise ValueError('This batch only uses existing author profiles')
    overlap = []
    for row in data['works']:
        if row['collective'] or row['kind'] not in {'poem', 'ci', 'prose'}:
            raise ValueError('Unsupported work: ' + row['title'])
        for ref in [row['source'], row['attribution_source']]:
            if not isinstance(ref['revision'], int) or ref['url'] != f"https://zh.wikisource.org/w/index.php?oldid={ref['revision']}":
                raise ValueError('Source revision mismatch: ' + row['title'])
            if len(ref['html_sha256']) != 64:
                raise ValueError('Missing source checksum: ' + row['title'])
        if row.get('allowed_existing_excerpt_id'):
            overlap.append(row)
    if len(overlap) != 1 or overlap[0]['title'] != '韩非子·说难':
        raise ValueError('Unexpected excerpt overlap')
    ordinary = {**data, 'works': [w for w in data['works'] if w not in overlap]}
    ids, people, selected, decisions = prepare(db, ordinary)
    if people:
        raise ValueError('Unexpected new author')
    for row in data['works']:
        author = db.execute('SELECT p.id FROM person p JOIN author_profile ap ON ap.person_id=p.id WHERE p.display_name=?',
                            (row['author'],)).fetchall()
        if len(author) != 1 or ids.get(row['author']) != author[0][0]:
            raise ValueError('Existing author mismatch: ' + row['author'])
    row = overlap[0]
    if row['allowed_existing_excerpt_id'] != EXCERPT or row['allowed_existing_excerpt_sha256'] != EXCERPT_HASH:
        raise ValueError('Unexpected approved excerpt')
    text = '\n'.join(row['body'])
    if digest(text.encode()) != row['source']['body_sha256']:
        raise ValueError('Source body hash mismatch: ' + row['title'])
    body = plain(text)
    found = False
    for old in db.execute('''SELECT w.id,w.display_title,v.display_text,
        string_agg(p.display_name,',') authors FROM work w
        JOIN work_version v ON v.id=w.preferred_version_id
        LEFT JOIN work_authorship a ON a.work_id=w.id AND a.role='author'
        LEFT JOIN person p ON p.id=a.person_id GROUP BY w.id,v.display_text'''):
        prior = plain(old['display_text'])
        if old['id'] == EXCERPT:
            if digest(old['display_text'].encode()) != EXCERPT_HASH or old['authors'] != '韩非' or prior not in body:
                raise ValueError('Reviewed excerpt changed')
            found = True
            continue
        if prior == body or min(len(prior), len(body)) >= 20 and (prior in body or body in prior):
            raise ValueError('Unreviewed text overlap: ' + old['display_title'])
        if min(len(prior), len(body)) / max(len(prior), len(body)) > .88 and difflib.SequenceMatcher(None, prior, body, autojunk=False).ratio() >= .94:
            raise ValueError('Unreviewed text variant: ' + old['display_title'])
    if not found:
        raise ValueError('Reviewed excerpt missing')
    for _, other in selected:
        old = plain('\n'.join(other['body']))
        if len(old) >= 20 and (old in body or body in old):
            raise ValueError('Overlap within batch: ' + other['title'])
    wid = 'E2-' + digest(row['title'].encode())[:20]
    decisions.append({'title': row['title'], 'state': 'selected', 'work_id': wid,
                      'approved_overlap': EXCERPT, 'reason': 'Existing excerpt remains unchanged; new work is the full chapter.'})
    selected = [(wid0.replace('P1-', 'E2-', 1), w) for wid0, w in selected]
    for decision in decisions:
        if decision['state'] == 'selected':
            decision['work_id'] = decision['work_id'].replace('P1-', 'E2-', 1)
    selected.append((wid, row))
    return ids, people, selected, decisions


def add_attribution_sources(package, selected, data):
    for wid, row in selected:
        ref = row['attribution_source']
        sid = stable_id(PREFIX, 'attribution:' + wid)
        package['sources.json']['sources'].append({
            'id': sid, 'title': ref['page'], 'url': ref['url'], 'version': str(ref['revision']),
            'locator': ref['locator'], 'capture_kind': 'attribution_reference', 'snapshot_complete': False,
            'checked_on': data['checked_on'], 'usage_note': '作者及作品来源核对。',
            'html_sha256': ref['html_sha256'], 'evidence_excerpt': ref['excerpt']})
        package[wid + '.json']['version']['supporting_source_ids'].append(sid)


def import_existing_authors(path=None, *, file=FILE, dry_run=False):
    return import_remaining(path, file=file, dry_run=dry_run, source=SOURCE, prefix=PREFIX,
                            preflight_fn=preflight, package_hook=add_attribution_sources)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(import_existing_authors(dry_run=args.dry_run), ensure_ascii=False, indent=2))
