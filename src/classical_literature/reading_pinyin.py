"""为缺少注音的正文追加字典与语境注音；不覆盖已有读音和正文。"""
import argparse
import json
import re
import uuid

from pypinyin import Style, lazy_pinyin
from sqlalchemy import text as sql_text

from .db import PROJECT_ROOT, connect
from .importer import digest, encode, insert, stable_id
from .school_expansion import assert_preserved, snapshot

PHRASES_FILE = PROJECT_ROOT/'data/editorial/reading-expansion/pinyin-phrases.json'
CJK = re.compile(r'[\u3400-\u9fff\U00020000-\U0002fa1f]')


def readings(text, phrases):
    values = lazy_pinyin(text, style=Style.TONE, errors=lambda part: list(part), strict=True)
    if len(values) != len(text):
        raise ValueError('Pinyin/codepoint length mismatch')
    # 长短语最后覆盖；每个字对应一个音节，标点不占注音记录。
    for phrase, reading in sorted(phrases.items(), key=lambda item: len(item[0])):
        replacement = reading.split()
        if len(replacement) != len(phrase):
            raise ValueError('Invalid phrase override: '+phrase)
        start = 0
        while (start := text.find(phrase, start)) != -1:
            values[start:start+len(phrase)] = replacement
            start += len(phrase)
    return values


def supplement_pinyin(path=None, *, dry_run=False):
    config = json.loads(PHRASES_FILE.read_text())
    with connect(path) as db:
        db.begin_import()
        before = snapshot(db)
        old = {r['id']: encode(dict(r)) for r in db.execute('SELECT * FROM pronunciation')}
        segments = db.execute("""SELECT s.id,s.text,w.id AS work_id FROM segment s
            JOIN work_version v ON v.id=s.work_version_id JOIN work w ON w.preferred_version_id=v.id
            WHERE s.kind IN ('title','sentence') AND w.status='draft' ORDER BY s.id""").fetchall()
        occupied = {(r['segment_id'], r['start_offset']) for r in db.execute('SELECT segment_id,start_offset FROM pronunciation')}
        rows, unresolved, work_ids = [], [], set()
        for segment in segments:
            missing = [i for i, char in enumerate(segment['text']) if CJK.fullmatch(char) and (segment['id'], i) not in occupied]
            if not missing:
                continue
            values = readings(segment['text'], config['phrases'])
            for i in missing:
                char, reading = segment['text'][i], values[i]
                if reading == char or CJK.search(reading):
                    unresolved.append({'segment_id': segment['id'], 'offset': i, 'char': char})
                    continue
                rows.append({'id': stable_id('reading-pinyin', segment['id'], str(i)),
                             'segment_id': segment['id'], 'start_offset': i, 'end_offset': i+1,
                             'character': char, 'reading': reading, 'scheme': 'pinyin_tone_mark',
                             'method': 'dictionary_context_draft', 'note': config['policy'], 'status': 'draft'})
                work_ids.add(segment['work_id'])
        if not rows:
            return {'status': 'reused', 'readings_added': 0, 'unresolved': unresolved}
        source_id = 'editorial:pinyin-context:2026-10-25'
        db.execute('INSERT INTO source(id,name,source_kind,access_method,usage_note) VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING',
                   (source_id, 'pypinyin 0.55.0与古诗文语境读音', 'editorial_package', 'local_files', config['policy']))
        batch = str(uuid.uuid4())
        insert(db, 'import_batch', id=batch, source_id=source_id, source_revision=digest(PHRASES_FILE.read_bytes()), status='running')
        payload = encode({'config': config, 'engine': 'pypinyin==0.55.0',
                          'readings': [[r['segment_id'], r['start_offset'], r['character'], r['reading']] for r in rows]})
        record = stable_id('pinyin-record', digest(payload.encode()))
        insert(db, 'source_record', id=record, batch_id=batch, source_id=source_id, source_revision='v1',
               record_key='missing-pronunciations', payload=payload, sha256=digest(payload.encode()),
               byte_size=len(payload.encode()), parse_status='valid')
        insert(db, 'import_batch_record', batch_id=batch, source_record_id=record, action='captured')
        columns = tuple(rows[0])
        statement = sql_text('INSERT INTO pronunciation ('+','.join(columns)+') VALUES ('+','.join(':'+column for column in columns)+')')
        for start in range(0, len(rows), 5000):
            db.connection.execute(statement, rows[start:start+5000])
        assert_preserved(db, before)
        current = {r['id']: encode(dict(r)) for r in db.execute('SELECT * FROM pronunciation')}
        if any(current.get(k) != value for k, value in old.items()):
            raise ValueError('Existing pronunciation changed')
        result = {'status': 'dry_run' if dry_run else 'applied', 'readings_added': len(rows),
                  'works_updated': len(work_ids), 'unresolved': unresolved, 'existing_rows_preserved': True}
        db.execute("UPDATE import_batch SET status='applied',summary=?,finished_at=CURRENT_TIMESTAMP WHERE id=?", (encode(result), batch))
        db.check_constraints()
        db.rollback() if dry_run else db.commit()
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    print(json.dumps(supplement_pinyin(dry_run=parser.parse_args().dry_run), ensure_ascii=False))
