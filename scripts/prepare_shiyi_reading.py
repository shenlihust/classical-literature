"""只提取诗意一刻明确自有、按 MIT 提供的精读稿；不复制其第三方译文。"""
import hashlib
import json
from collections import Counter, defaultdict

from classical_literature.db import connect
from scripts.prepare_open_reading import CACHE, OUT, plain


def main():
    directory = CACHE/'shiyi-yike'
    manifest = json.loads((directory/'capture-manifest.json').read_text())
    metadata = {r['id']: r for r in json.loads((directory/'data/poems/index.json').read_text())['poems']}
    originals = {}
    for file in (directory/'data/poems/chunks').glob('*.json'):
        for row in json.loads(file.read_text()):
            originals[row['id']] = '\n'.join(row['lines'])
    with connect(readonly=True) as db:
        works = [dict(r) for r in db.execute('SELECT w.id,w.display_title,v.id AS version_id,v.display_text FROM work w JOIN work_version v ON v.id=w.preferred_version_id')]
        occupied = defaultdict(set)
        for r in db.execute('SELECT DISTINCT work_version_id,kind FROM teaching_content'):
            occupied[r[0]].add(r[1])
    index = defaultdict(list)
    for w in works:
        index[plain(w['display_text'])].append(w)
    path = 'data/deep-readings.json'
    capture = next(r for r in manifest['records'] if r['path'] == path)
    selected, decisions = [], []
    for row in json.loads((directory/path).read_text())['poems']:
        info = metadata[row['id']]
        matches = index[plain(originals[row['id']])]
        if len(matches) != 1:
            decisions.append({'id': row['id'], 'title': info['title'], 'decision': 'body_not_unique_or_mismatch'})
            continue
        w = matches[0]
        missing = {'background', 'annotation', 'appreciation'}-occupied[w['version_id']]
        if not missing:
            decisions.append({'id': row['id'], 'title': info['title'], 'decision': 'already_complete'})
            continue
        notes = []
        for note in row['annotations']:
            for term in note['term'].split('／'):
                if term in w['display_text']:
                    notes.append({'term': term, 'content': note['gloss']})
        if not notes:
            decisions.append({'id': row['id'], 'title': info['title'], 'decision': 'no_valid_annotations'})
            continue
        selected.append({'work_id': w['id'], 'version_id': w['version_id'], 'title': w['display_title'],
                         'canonical_body_sha256': hashlib.sha256(w['display_text'].encode()).hexdigest(),
                         'source': {**capture, 'repo': manifest['repo'], 'revision': manifest['revision'],
                                    'record_key': row['id'], 'license': 'MIT',
                                    'license_url': f"https://github.com/{manifest['repo']}/blob/{manifest['revision']}/LICENSE",
                                    'attribution': 'Copyright (c) 2026 thewind',
                                    'method': 'upstream_editorial_reading',
                                    'changes': '仅采用项目原创精读稿；按忽略标点的原文匹配；章法导览合并为赏析；复合注释词拆分。未采用第三方译文。'},
                         'annotations': notes, 'background': row['background'],
                         'appreciation': '\n\n'.join(row['guide'][k] for k in ('summary', 'turn', 'craft')),
                         'missing_kinds': sorted(missing), 'author': info['author'],
                         'canonical_text': w['display_text']})
        decisions.append({'id': row['id'], 'title': info['title'], 'work_id': w['id'], 'decision': 'selected_original_editorial'})
    (OUT/'shiyi-candidates.json').write_text(json.dumps({'works': selected}, ensure_ascii=False, indent=2)+'\n')
    (OUT/'shiyi-audit.json').write_text(json.dumps({'decisions': decisions}, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({'counts': dict(Counter(r['decision'] for r in decisions)),
                      'selected': [r['title'] for r in selected]}, ensure_ascii=False))


if __name__ == '__main__':
    main()
