"""编选名句及 Unicode 码点锚点；不修改原文、句段或其版本。"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from .db import PROJECT_ROOT, connect
from .importer import digest, insert
from .validation import require, unique

DEFAULT_INPUT = PROJECT_ROOT / 'data/editorial/work-quotes.json'
FIELDS = ('id', 'work_version_id', 'text', 'selection_note')


def validate_quotes(db, rows):
    unique(rows)
    for row in rows:
        require(set(row) == set(FIELDS) | {'anchors'}, '名句字段不完整或含未知字段')
        require(all(row[k] for k in FIELDS) and row['anchors'], '名句或选编说明、锚点不能为空')
        fragments = []
        previous = None
        for anchor in row['anchors']:
            require(set(anchor) == {'segment_id', 'start_offset', 'end_offset'}, '名句锚点字段不完整')
            segment = db.execute('''SELECT s.text,s.ordinal,p.ordinal AS paragraph_order
                FROM segment s JOIN segment p ON p.id=s.parent_segment_id
                WHERE s.id=? AND s.work_version_id=? AND s.kind='sentence' ''',
                (anchor['segment_id'], row['work_version_id'])).fetchone()
            require(segment, '名句锚点不属于指定版本的正文句段')
            start, end = anchor['start_offset'], anchor['end_offset']
            require(type(start) is int and type(end) is int and 0 <= start < end <= len(segment['text']),
                    '名句锚点超出 Unicode 码点范围')
            position = (segment['paragraph_order'], segment['ordinal'], start)
            require(previous is None or position >= previous, '名句锚点顺序错误或重叠')
            previous = (segment['paragraph_order'], segment['ordinal'], end)
            fragments.append(segment['text'][start:end])
        require(''.join(fragments) == row['text'], '名句与原文锚点不一致')


def apply_quotes(path=None, input_path=DEFAULT_INPUT):
    raw = Path(input_path).read_bytes()
    payload = json.loads(raw)
    rows = payload['quotes']
    with connect(path) as db:
        db.begin_import()
        validate_quotes(db, rows)
        db.connection.exec_driver_sql((PROJECT_ROOT / 'db/updates/work-quotes.sql').read_text())
        added = 0
        for row in rows:
            expected = {k: row[k] for k in FIELDS} | {'status': 'draft'}
            existing = db.execute('SELECT * FROM work_quote WHERE id=?', (row['id'],)).fetchone()
            if existing:
                require(dict(existing) == expected, '已有名句与编辑稿不一致，拒绝覆盖')
                anchors = [dict(a) for a in db.execute('''SELECT segment_id,start_offset,end_offset
                    FROM work_quote_anchor WHERE quote_id=? ORDER BY sequence''', (row['id'],))]
                require(anchors == row['anchors'], '已有名句锚点与编辑稿不一致，拒绝覆盖')
                continue
            insert(db, 'work_quote', **expected)
            for sequence, anchor in enumerate(row['anchors']):
                insert(db, 'work_quote_anchor', quote_id=row['id'], work_version_id=row['work_version_id'],
                       sequence=sequence, **anchor)
            insert(db, 'revision_log', id=str(uuid.uuid4()), entity_table='work_quote', entity_id=row['id'],
                   revision=payload['revision'], action='editorial_update', actor='ai_editor',
                   reason='用户授权原文名句高亮；选句稿SHA256=' + digest(raw))
            added += 1
        db.check_constraints()
        db.commit()
    return {'quotes_added': added, 'quotes_verified': len(rows)}
