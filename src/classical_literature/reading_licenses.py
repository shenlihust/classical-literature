"""为已导入的本项目原创阅读资料追加内容许可证据，不改写正文和阅读内容。"""
import json

from .db import connect
from .importer import digest, encode, stable_id
from .reading_expansion import DIRECTORY, build_items, resolve_work


def register_reading_licenses(path=None):
    added, items = 0, 0
    with connect(path) as db:
        db.begin_import()
        legacy = [dict(r) for r in db.execute("SELECT t.*,w.display_title,w.id AS work_id FROM teaching_content t JOIN work_version v ON v.id=t.work_version_id JOIN work w ON w.id=v.work_id WHERE t.method IN ('ai_authored','ai_synthesized_from_chinese_references') AND w.id ~ '^W[0-9]{2}$' ORDER BY w.id,t.id")]
        if legacy:
            sid = 'editorial:project-original-reading-license'
            db.execute('INSERT INTO source(id,name,source_kind,access_method,usage_note) VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING',
                       (sid, '古诗文项目初始独立阅读稿', 'editorial_package', 'local_files', '初始样本中的项目独立整理阅读内容；不包含参考材料原文。'))
            for wid in sorted({r['work_id'] for r in legacy}):
                rows = [r for r in legacy if r['work_id'] == wid]
                docid = stable_id('project-original-reading-document', wid)
                citation = stable_id('project-original-reading-citation', docid)
                if not db.execute('SELECT id FROM source_document WHERE id=?', (docid,)).fetchone():
                    db.execute('INSERT INTO source_document(id,source_id,title,url,external_id,version,license_note,rights_status,capture_kind,snapshot_complete,checked_on,metadata_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                               (docid, sid, rows[0]['display_title']+' · 项目独立阅读稿', None, wid,
                                digest(encode(rows).encode()), 'CC-BY-SA-4.0', 'open_license', 'project_authored_json', 0, '2026-10-25',
                                encode({'attribution': '古诗文项目贡献者（AI 辅助整理）',
                                        'license_url': 'https://creativecommons.org/licenses/by-sa/4.0/',
                                        'changes': '初始样本独立整理稿；参考资料用于事实核对，未复制其现代译注。'})))
                    db.execute('INSERT INTO citation(id,source_document_id,locator,retrieved_at) VALUES (?,?,?,?)',
                               (citation, docid, 'data/samples/v1/'+wid+'.json；data/editorial/reading-enrichment.json', '2026-10-25'))
                    added += 1
                for row in rows:
                    if not db.execute('SELECT 1 FROM teaching_evidence WHERE teaching_content_id=? AND citation_id=?', (row['id'], citation)).fetchone():
                        db.execute('INSERT INTO teaching_evidence(teaching_content_id,citation_id,note) VALUES (?,?,?)',
                                   (row['id'], citation, '项目独立整理内容；CC BY-SA 4.0；原有资料出处作为事实与原文参考保留。'))
                        items += 1
        for file in sorted(DIRECTORY.glob('*.json')):
            sid = 'editorial:reading-expansion:'+file.stem
            package = db.execute('SELECT fingerprint FROM imported_package WHERE source_id=?', (sid,)).fetchone()
            if not package:
                continue
            if package['fingerprint'] != digest(file.read_bytes()):
                raise ValueError('Original reading package changed before license registration')
            data = json.loads(file.read_text())
            if data['method'] != 'ai_original_reading':
                continue
            docid = stable_id('project-reading-license-document', sid)
            citation = stable_id('project-reading-license-citation', docid)
            if not db.execute('SELECT id FROM source_document WHERE id=?', (docid,)).fetchone():
                db.execute('INSERT INTO source_document(id,source_id,title,url,external_id,version,license_note,rights_status,capture_kind,snapshot_complete,checked_on,metadata_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                           (docid, sid, data['title']+' · 项目独立整理', None, file.name, package['fingerprint'],
                            'CC-BY-SA-4.0', 'open_license', 'project_authored_json', 0, '2026-10-25',
                            encode({'attribution': '古诗文项目贡献者（AI 辅助整理）',
                                    'license_url': 'https://creativecommons.org/licenses/by-sa/4.0/',
                                    'changes': '依据古代原文逐篇独立整理，包含 AI 辅助内容，待人工终审。'})))
                db.execute('INSERT INTO citation(id,source_document_id,locator,retrieved_at) VALUES (?,?,?,?)',
                           (citation, docid, 'data/editorial/reading-expansion/reviewed/'+file.name, '2026-10-25'))
                added += 1
            for row in data['works']:
                work = resolve_work(db, row)
                for number, _ in enumerate(build_items(db, work, row)):
                    tid = stable_id('reading-item', sid, work['id'], str(number))
                    if not db.execute('SELECT id FROM teaching_content WHERE id=?', (tid,)).fetchone():
                        raise ValueError('Original reading item is missing: '+tid)
                    exists = db.execute('SELECT 1 FROM teaching_evidence WHERE teaching_content_id=? AND citation_id=?', (tid, citation)).fetchone()
                    if not exists:
                        db.execute('INSERT INTO teaching_evidence(teaching_content_id,citation_id,note) VALUES (?,?,?)',
                                   (tid, citation, '项目独立整理内容；CC BY-SA 4.0；古代原文出处仅为理解依据。'))
                        items += 1
        db.check_constraints()
        db.commit()
    return {'documents_added': added, 'reading_license_links_added': items}


if __name__ == '__main__':
    print(json.dumps(register_reading_licenses(), ensure_ascii=False))
