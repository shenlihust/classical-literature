"""输出实际阅读资料覆盖率及逐篇缺项；不把自动注音等同于译注完整。"""
import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from classical_literature.db import connect
from classical_literature.reading_pinyin import CJK


def audit():
    required = {'translation', 'annotation', 'background', 'appreciation'}
    with connect(readonly=True) as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
        kinds = {}
        for row in db.execute('SELECT work_version_id,kind,count(*) AS amount FROM teaching_content GROUP BY work_version_id,kind'):
            kinds.setdefault(row['work_version_id'], {})[row['kind']] = row['amount']
        people = {}
        for row in db.execute('SELECT a.work_id,p.display_name FROM work_authorship a JOIN person p ON p.id=a.person_id ORDER BY a.work_id,p.display_name'):
            people.setdefault(row['work_id'], []).append(row['display_name'])
        works = []
        for row in db.execute('SELECT id,display_title,kind,status,preferred_version_id FROM work ORDER BY id'):
            coverage = kinds.get(row['preferred_version_id'], {})
            works.append({'id': row['id'], 'title': row['display_title'], 'authors': people.get(row['id'], []),
                          'kind': row['kind'], 'status': row['status'], 'reading_items': coverage,
                          'missing_reading_kinds': sorted(required-set(coverage))})
        populated = {(r[0], r[1]) for r in db.execute('SELECT segment_id,start_offset FROM pronunciation')}
        unresolved = []
        for row in db.execute("SELECT id,text FROM segment WHERE kind IN ('title','sentence')"):
            unresolved.extend({'segment_id': row['id'], 'offset': i, 'char': char}
                              for i, char in enumerate(row['text']) if CJK.fullmatch(char) and (row['id'], i) not in populated)
        license_coverage = {
            'total_reading_items': db.execute('SELECT count(*) FROM teaching_content').fetchone()[0],
            'items_without_open_license_evidence': db.execute("""SELECT count(*) FROM teaching_content t
                WHERE NOT EXISTS (SELECT 1 FROM teaching_evidence e JOIN citation c ON c.id=e.citation_id
                    JOIN source_document d ON d.id=c.source_document_id
                    WHERE e.teaching_content_id=t.id AND d.rights_status='open_license')""").fetchone()[0],
            'items_by_license': {r[0]: r[1] for r in db.execute("""SELECT d.license_note,count(DISTINCT t.id)
                FROM teaching_content t JOIN teaching_evidence e ON e.teaching_content_id=t.id
                JOIN citation c ON c.id=e.citation_id JOIN source_document d ON d.id=c.source_document_id
                WHERE d.rights_status='open_license' GROUP BY d.license_note ORDER BY d.license_note""")},
        }
        return {'generated_at': datetime.now(timezone.utc).isoformat(),
                'scope': '本地全部正文（含草稿）；有资料不等于已完成人工审校。',
                'total_works': len(works),
                'works_with_all_four_reading_kinds': sum(not w['missing_reading_kinds'] for w in works),
                'missing_by_kind': dict(sorted(Counter(k for w in works for k in w['missing_reading_kinds']).items())),
                'unresolved_pronunciation_positions': len(unresolved), 'unresolved_pronunciations': unresolved,
                'license_coverage': license_coverage,
                'works': works}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    report = audit()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
        report = {k: v for k, v in report.items() if k not in ('works', 'unresolved_pronunciations')}
    print(json.dumps(report, ensure_ascii=False, indent=2))
