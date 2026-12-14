"""记录全部现有作品的阅读缺项，并抽取开放语料中可对齐的候选；不自动发布译文。"""
import hashlib
import json
import re
import tarfile
from pathlib import Path, PurePosixPath

from opencc import OpenCC

from classical_literature.db import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'data/editorial/reading-expansion'
CONVERT = OpenCC('t2s')


def plain(value):
    return re.sub(r'[^\u3400-\u9fff]', '', CONVERT.convert(value))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with connect(readonly=True) as db:
        works = [dict(r) for r in db.execute("""SELECT w.id,w.display_title,w.kind,v.id AS version_id,
            v.display_text,string_agg(p.display_name,',') AS authors FROM work w
            JOIN work_version v ON v.id=w.preferred_version_id
            LEFT JOIN work_authorship a ON a.work_id=w.id LEFT JOIN person p ON p.id=a.person_id
            GROUP BY w.id,v.id ORDER BY w.id""")]
        for w in works:
            w['teaching_counts'] = {r['kind']: r['count'] for r in db.execute(
                'SELECT kind,count(*) FROM teaching_content WHERE work_version_id=? GROUP BY kind', (w['version_id'],))}
            w['pronunciation_count'] = db.execute('SELECT count(*) FROM pronunciation p JOIN segment s ON s.id=p.segment_id WHERE s.work_version_id=?', (w['version_id'],)).fetchone()[0]
            w['segments'] = [dict(r) for r in db.execute("SELECT id,kind,text,parent_segment_id,ordinal FROM segment WHERE work_version_id=? ORDER BY ordinal,id", (w['version_id'],))]
    (OUT/'coverage-before.json').write_text(json.dumps({'works': works}, ensure_ascii=False, indent=2)+'\n')
    target_keys = {(author, plain(w['display_text'])) for w in works for author in (w['authors'] or '').split(',')}
    reference = ROOT/'data/editorial/author-coverage'
    for f in reference.glob('author-*.json'):
        for w in json.loads(f.read_text())['reference_works']:
            target_keys.add((w['author'], plain(w['body'])))
    names = {n for n, _ in target_keys}
    candidate_rows = []
    archive = ROOT/'var/reference-corpora/mobvoi/poetry-translation.tar.bz2'
    assert hashlib.md5(archive.read_bytes()).hexdigest() == '42ca0782bdc0165b8e5a68186d04aa8c'
    with tarfile.open(archive, mode='r|bz2') as tf:
        for member in tf:
            name = PurePosixPath(member.name).stem
            if not member.isfile() or name not in names or not member.name.endswith('.json'):
                continue
            raw = tf.extractfile(member).read()
            for index, row in enumerate(json.loads(raw)):
                if (name, plain(''.join(row['paragraph']))) in target_keys:
                    candidate_rows.append({'author': name, 'member': member.name, 'index': index,
                                           'member_sha256': hashlib.sha256(raw).hexdigest(),
                                           'record': row, 'status': 'unreviewed'})
    (OUT/'translation-candidates.json').write_text(json.dumps({'source': 'mobvoi/seq-monkey-data',
        'license': 'Apache-2.0', 'archive_md5': '42ca0782bdc0165b8e5a68186d04aa8c',
        'usage': '仅供校读，已发现明显误译，不自动导入。', 'records': candidate_rows}, ensure_ascii=False, indent=2)+'\n')
    print('works', len(works), 'translation_candidates', len(candidate_rows), flush=True)


if __name__ == '__main__':
    main()
