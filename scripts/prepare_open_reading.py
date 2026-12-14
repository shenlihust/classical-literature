"""将 MIT 古文译注与正文严格匹配，生成可追溯候选包；不写数据库。"""
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from opencc import OpenCC

from classical_literature.db import connect

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT/'var/reference-corpora/open-reading'
OUT = ROOT/'data/editorial/open-reading'
CONVERT = OpenCC('t2s')


def plain(value):
    return re.sub(r'[^\u3400-\u9fff\U00020000-\U0002fa1f]', '', CONVERT.convert(value)).replace('馀', '余')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with connect(readonly=True) as db:
        works = [dict(r) for r in db.execute('SELECT w.id,w.display_title,v.id AS version_id,v.display_text FROM work w JOIN work_version v ON v.id=w.preferred_version_id ORDER BY w.id')]
        occupied = defaultdict(set)
        for r in db.execute('SELECT DISTINCT work_version_id,kind FROM teaching_content'):
            occupied[r[0]].add(r[1])
        authors = defaultdict(set)
        for r in db.execute('SELECT a.work_id,p.display_name FROM work_authorship a JOIN person p ON p.id=a.person_id'):
            authors[r[0]].add(plain(r[1]))
    by_body = defaultdict(list)
    by_title = defaultdict(list)
    for w in works:
        by_body[plain(w['display_text'])].append(w)
        by_title[plain(w['display_title'])].append(w)
    directory = CACHE/'guwenguanzhi'
    manifest = json.loads((directory/'capture-manifest.json').read_text())
    captured = {r['path']: r for r in manifest['records']}
    selected, decisions = [], []
    for file in sorted((directory/'data/articles').rglob('*.json')):
        data = json.loads(file.read_text())
        source_text = '\n'.join(p['original'] for p in data['paragraphs'])
        path = file.relative_to(directory).as_posix()
        matches = by_body.get(plain(source_text), [])
        if len(matches) > 1:
            matches = [w for w in matches if plain(data['author']['name']) in authors[w['id']]]
        if len(matches) != 1:
            close = by_title.get(plain(data['title']), [])
            decisions.append({'source_path': path, 'title': data['title'], 'decision': 'body_mismatch' if close else 'not_in_catalog',
                              'possible_work_ids': [w['id'] for w in close]})
            continue
        w = matches[0]
        missing = {'translation', 'annotation', 'background', 'appreciation'}-occupied[w['version_id']]
        if not missing:
            decisions.append({'source_path': path, 'title': data['title'], 'work_id': w['id'], 'decision': 'already_complete'})
            continue
        notes = {}
        for p in data['paragraphs']:
            for s in p.get('sentences', []):
                for word in s.get('words', []):
                    term = CONVERT.convert(word.get('word', ''))
                    meaning = word.get('meaning', '').strip()
                    if len(term) >= 2 and meaning and term in w['display_text'] and term not in notes:
                        notes[term] = meaning
        row = {'work_id': w['id'], 'version_id': w['version_id'], 'title': w['display_title'],
               'canonical_body_sha256': hashlib.sha256(w['display_text'].encode()).hexdigest(),
               'source': {'repo': manifest['repo'], 'revision': manifest['revision'], 'path': path,
                          **captured[path], 'license': 'MIT', 'license_url': f"https://github.com/{manifest['repo']}/blob/{manifest['revision']}/LICENSE",
                          'attribution': 'Copyright (c) 2026 古文观止 AI', 'method': 'upstream_ai_reading',
                          'changes': '繁简转换；忽略标点和馀/余进行全文匹配；译文按原文段落合并；字词注释筛选为正文实存的多字词。'},
               'translation': '\n\n'.join(CONVERT.convert(p['translation']).strip() for p in data['paragraphs']),
               'annotations': [{'term': t, 'content': CONVERT.convert(m)} for t, m in notes.items()],
               'background': CONVERT.convert(data.get('background', '')).strip(),
               'appreciation': CONVERT.convert(data.get('appreciation', '')).strip(),
               'missing_kinds': sorted(missing)}
        if not row['annotations'] or not row['background'] or not row['appreciation']:
            decisions.append({'source_path': path, 'title': data['title'], 'decision': 'incomplete_source'})
            continue
        selected.append(row)
        decisions.append({'source_path': path, 'title': data['title'], 'work_id': w['id'], 'decision': 'selected_exact_body'})
    report = {'source': manifest['repo'], 'revision': manifest['revision'], 'license': 'MIT',
              'counts': dict(Counter(r['decision'] for r in decisions)), 'decisions': decisions}
    (OUT/'guwenguanzhi-candidates.json').write_text(json.dumps({'works': selected}, ensure_ascii=False, indent=2)+'\n')
    (OUT/'guwenguanzhi-audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({'counts': report['counts'], 'selected': [r['title'] for r in selected]}, ensure_ascii=False))


if __name__ == '__main__':
    main()
