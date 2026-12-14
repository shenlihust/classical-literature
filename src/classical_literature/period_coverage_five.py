"""Append five source-checked works for existing authors."""
import argparse
import difflib
import json

from .db import PROJECT_ROOT
from .importer import digest
from .priority_one import plain, prepare
from .remaining_priority import import_remaining

FILE = PROJECT_ROOT / 'data/editorial/period-coverage-five/curated.json'
SOURCE = 'curated:period-coverage-five:2026-10-28'
PREFIX = 'period-coverage-five-source'
FULL_TITLE = '哀江南赋并序'
EXCERPT = 'R2-ad342bd4768ef5b09995'
WORKS = {
    FULL_TITLE: ('庾信', '哀江南賦', 3656893),
    '入朝曲': ('谢朓', '隨王鼔吹曲十首', 1966654),
    '登金陵雨花台望大江': ('高启', '列朝詩集/甲04下', 2504910),
    '赠秀才入军·浩浩洪流': ('嵇康', '贈秀才入軍 (浩浩洪流)', 65190),
    '明夷待访录·原臣': ('黄宗羲', '明夷待訪錄', 2583858),
}


def preflight(db, data):
    if data['people'] or len(data['works']) != 5 or {w['title'] for w in data['works']} != set(WORKS):
        raise ValueError('Unexpected scope')
    for row in data['works']:
        author, page, revision = WORKS[row['title']]
        ref = row['source']
        if (row['author'] != author or row['collective'] or ref['page'] != page
                or ref['revision'] != revision or ref['url'] != f'https://zh.wikisource.org/w/index.php?oldid={revision}'
                or len(ref['html_sha256']) != 64 or plain(author) not in plain(ref['source_header'])):
            raise ValueError('Unexpected author or source: ' + row['title'])
        body = '\n'.join(row['body'])
        if not body or digest(body.encode()) != ref['body_sha256']:
            raise ValueError('Text checksum mismatch: ' + row['title'])
        if any(s in body for s in ('〈', '〉', '一作「', 'Public domain', '姊妹计划')):
            raise ValueError('Annotation mixed into text: ' + row['title'])
    full = next(row for row in data['works'] if row['title'] == FULL_TITLE)
    ids, people, selected, decisions = prepare(db, {'people': [], 'works': [w for w in data['works'] if w is not full]})
    if people:
        raise ValueError('Unexpected new author')
    authors = list(db.execute('''SELECT DISTINCT p.id,p.display_name FROM person p
        JOIN author_profile ap ON ap.person_id=p.id LEFT JOIN person_name n ON n.person_id=p.id
        WHERE p.display_name=? OR n.name=?''', ('庾信', '庾信')))
    if len(authors) != 1 or authors[0]['display_name'] != '庾信':
        raise ValueError('Ambiguous author: 庾信')
    ids['庾信'] = authors[0]['id']
    text = plain('\n'.join(full['body']))
    excerpt_found = False
    existing = db.execute('''SELECT w.id,w.display_title,v.display_text,
        string_agg(p.display_name,',') AS authors FROM work w
        JOIN work_version v ON v.id=w.preferred_version_id
        LEFT JOIN work_authorship a ON a.work_id=w.id AND a.role='author'
        LEFT JOIN person p ON p.id=a.person_id GROUP BY w.id,v.display_text''')
    for old in existing:
        prior = plain(old['display_text'])
        if old['id'] == EXCERPT:
            if old['display_title'] != '哀江南赋·节选' or old['authors'] != '庾信' or len(prior) != 480 or prior not in text:
                raise ValueError('Existing excerpt changed or not contained in full text')
            excerpt_found = True
            continue
        if prior == text or (min(len(prior), len(text)) >= 20 and (prior in text or text in prior)):
            raise ValueError('Full text duplicate or overlap requires review: ' + old['display_title'])
        if (min(len(prior), len(text)) / max(len(prior), len(text)) > .88
                and difflib.SequenceMatcher(None, prior, text, autojunk=False).ratio() >= .94):
            raise ValueError('Possible full-text variant requires review: ' + old['display_title'])
        if old['display_title'] == FULL_TITLE:
            raise ValueError('Same title requires review: ' + FULL_TITLE)
    # Test databases may omit the pre-existing excerpt; its presence is verified in the live dry run.
    wid = 'P3-' + digest(FULL_TITLE.encode())[:20]
    selected = [(wid, full)] + [(old.replace('P1-', 'P3-', 1), row) for old, row in selected]
    for decision in decisions:
        if decision['state'] == 'selected':
            decision['work_id'] = decision['work_id'].replace('P1-', 'P3-', 1)
    decisions.insert(0, {'title': FULL_TITLE, 'state': 'selected', 'work_id': wid,
                         'existing_excerpt_verified': excerpt_found})
    return ids, people, selected, decisions


def import_period_five(path=None, *, file=FILE, dry_run=False):
    return import_remaining(path, file=file, dry_run=dry_run, source=SOURCE, prefix=PREFIX, preflight_fn=preflight)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(import_period_five(dry_run=args.dry_run), ensure_ascii=False, indent=2))
