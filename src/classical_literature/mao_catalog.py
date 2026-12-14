"""1996年目录之后追加2017年版附录11条；不改已有记录、不导入受保护正文。"""
import json
import uuid

from .db import connect
from .importer import digest, encode, insert, stable_id
from .school_expansion import DIRECTORY

SOURCE = 'curated:mao-catalog:2017-additions'


def correct_catalog_titles(path=None):
    """出版社音频目录的明显录入错误；原始 source_title 留存不动。"""
    with connect(path) as db:
        db.execute("""UPDATE author_catalog_entry SET title=?,editorial_note=?
            WHERE title=? AND id LIKE 'mao-1996:%'""",
            ('蝶恋花·答李淑一', '1996年版出版社音频目录误录为答礼淑一，按2017年版目录校正；原始标题保留。', '蝶恋花·答礼淑一'))
        db.commit()


def import_additions(path=None):
    raw = (DIRECTORY/'mao-catalog-additions.json').read_bytes()
    data = json.loads(raw)
    fingerprint = digest(raw)
    with connect(path) as db:
        db.begin_import()
        old = db.execute('SELECT fingerprint FROM imported_package WHERE source_id=?', (SOURCE,)).fetchone()
        if old:
            if old[0] != fingerprint:
                raise ValueError('Catalog input changed; explicit revision required')
            return {'status': 'reused', 'added': 0}
        pid = db.execute("SELECT id FROM person WHERE display_name='毛泽东'").fetchone()[0]
        count = db.execute('SELECT count(*) FROM author_catalog_entry WHERE person_id=?', (pid,)).fetchone()[0]
        if count != 67 or len(data['entries']) != 11:
            raise ValueError('Expected existing 67 entries and 11 additions')
        batch, sid = str(uuid.uuid4()), 'mao-catalog:2017-appendix'
        insert(db, 'source', id=SOURCE, name=data['title'], source_kind='editorial_package',
               access_method='bibliographic_metadata', usage_note=data['scope_note'])
        insert(db, 'source_document', id=sid, source_id=SOURCE, title=data['title'],
               url=data['source_url'], version=data['edition'], license_note=data['scope_note'],
               rights_status='reference_only', capture_kind='catalog_metadata', snapshot_complete=0,
               checked_on='2026-10-25', metadata_json=encode({'corroborating_url': data['corroborating_url']}))
        insert(db, 'import_batch', id=batch, source_id=SOURCE, source_revision='v1', status='running')
        rid = stable_id('mao-catalog-record', fingerprint)
        insert(db, 'source_record', id=rid, batch_id=batch, source_id=SOURCE, source_document_id=sid,
               source_revision='v1', record_key='mao-catalog-additions.json', payload=raw.decode(),
               sha256=fingerprint, byte_size=len(raw), parse_status='valid')
        insert(db, 'import_batch_record', batch_id=batch, source_record_id=rid, action='captured')
        for row in data['entries']:
            insert(db, 'author_catalog_entry', id=f"mao-2017:{row['ordinal']}", person_id=pid,
                   source_document_id=sid, ordinal=row['ordinal'], title=row['title'],
                   source_title=row['source_title'], section='2017年版增收',
                   editorial_note='附录原始顺序定位；同题作品分别保留。',
                   text_state='awaiting_user_text', status='draft')
        summary = {'status': 'applied', 'added': 11, 'catalog_total': 78, 'full_texts_added': 0}
        insert(db, 'imported_package', source_id=SOURCE, applied_batch_id=batch, fingerprint=fingerprint)
        db.execute("UPDATE import_batch SET status='applied',summary=?,finished_at=CURRENT_TIMESTAMP WHERE id=?", (encode(summary), batch))
        db.check_constraints()
        db.commit()
        return summary


if __name__ == '__main__':
    print(json.dumps(import_additions(), ensure_ascii=False))
    correct_catalog_titles()
