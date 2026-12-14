"""下载固定版本的开放译注候选及许可；不直接导入正文或阅读资料。"""
import hashlib
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'var/reference-corpora/open-reading'
SOURCES = {
    'guwenguanzhi': {
        'repo': 'niuniu-869/guwenguanzhi',
        'revision': '3f20cb23c0e14eeeffb405bc19d32c43b7f6e5b6',
        'license': 'MIT',
        'files': ['README.md', 'LICENSE', 'docs/quality_audit_2026-04-13.md'],
        'prefixes': ['data/articles/'],
    },
    'shiyi-yike': {
        'repo': 'Kua-Fu/shiyi-yike',
        'revision': '9150eb49be1a935e16a4325cce5f54fcdca3e68e',
        'license': 'MIT (project-original deep reading only)',
        'files': ['README.md', 'LICENSE', 'CONTENT_LICENSE_AUDIT.md', 'THIRD_PARTY_NOTICES.md',
                  'data/deep-readings.json', 'data/poems/index.json',
                  *['data/poems/chunks/'+name+'.json' for name in [
                      'song-00', 'song-01', 'song-03', 'song-04', 'tang-00', 'tang-01',
                      'tang-02', 'tang-03', 'tang-07', 'tang-08']]],
        'prefixes': [],
    },
}


def fetch(url):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'classical-literature-source-audit/1.0'})
            with urllib.request.urlopen(req, timeout=45) as response:
                return response.read()
        except OSError:
            if attempt == 3:
                raise
            time.sleep(1+attempt)


def main():
    for key, config in SOURCES.items():
        directory = OUT/key
        directory.mkdir(parents=True, exist_ok=True)
        tree_url = f"https://api.github.com/repos/{config['repo']}/git/trees/{config['revision']}?recursive=1"
        tree = json.loads(fetch(tree_url))
        if tree.get('truncated'):
            raise ValueError('Source tree incomplete: '+key)
        selected = [r for r in tree['tree'] if r['type'] == 'blob' and
                    (r['path'] in config['files'] or any(r['path'].startswith(p) for p in config['prefixes']))]
        if not set(config['files']) <= {r['path'] for r in selected}:
            raise ValueError('Required source/permission file missing: '+key)

        def capture(row):
            url = f"https://raw.githubusercontent.com/{config['repo']}/{config['revision']}/"+urllib.parse.quote(row['path'])
            target = directory/row['path']
            raw = target.read_bytes() if target.exists() else fetch(url)
            git_hash = hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
            if git_hash != row['sha']:
                raise ValueError('Source hash mismatch: '+row['path'])
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.write_bytes(raw)
            return {'path': row['path'], 'url': url, 'git_blob_sha': git_hash,
                    'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}

        with ThreadPoolExecutor(max_workers=6) as pool:
            records = list(pool.map(capture, selected))
        manifest = {**config, 'captured_on': '2026-10-25', 'tree_sha': tree['sha'], 'records': records}
        (directory/'capture-manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n')
        print(json.dumps({'source': key, 'captured_files': len(records), 'bytes': sum(r['bytes'] for r in records)}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
