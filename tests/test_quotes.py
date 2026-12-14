import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from classical_literature.app import create_app
from classical_literature.db import connect
from classical_literature.quotes import DEFAULT_INPUT, apply_quotes
from classical_literature.validation import PackageError


def text_fingerprint(db):
    rows = [tuple(r) for r in db.execute('SELECT id,text FROM segment ORDER BY id')]
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode()).hexdigest()


def test_quotes_exact_spans_immutable_text_and_visibility(loaded_db):
    with connect(loaded_db, readonly=True) as db:
        before = text_fingerprint(db)
    assert apply_quotes(loaded_db) == {'quotes_added': 26, 'quotes_verified': 26}
    assert apply_quotes(loaded_db)['quotes_added'] == 0
    client = TestClient(create_app(loaded_db, preview=True), base_url='http://127.0.0.1')
    for i in range(1, 21):
        work = client.get(f'/api/works/W{i:02}').json()
        segments = {s['id']: s['text'] for p in work['paragraphs'] for s in p['sentences']}
        assert work['quotes']
        for quote in work['quotes']:
            assert ''.join(segments[a['segment_id']][a['start_offset']:a['end_offset']]
                           for a in quote['anchors']) == quote['text']
    q = client.get('/api/works/W09').json()['quotes'][0]
    assert q['text'] == '明月几时有？把酒问青天。' and len(q['anchors']) == 2
    with connect(loaded_db) as db:
        assert text_fingerprint(db) == before
        db.execute("UPDATE work_review SET reviewer_kind='human',reviewer_name='test reviewer',status='approved' WHERE work_version_id='W09-v1'")
        db.execute("UPDATE work_version SET status='published' WHERE id='W09-v1'")
        db.execute("UPDATE work SET status='published' WHERE id='W09'")
        db.commit()
    public = TestClient(create_app(loaded_db), base_url='http://127.0.0.1')
    assert public.get('/api/works/W09').json()['quotes'] == []
    with connect(loaded_db) as db:
        db.execute("UPDATE work_quote SET status='published' WHERE id='Q-W09-01'")
        db.commit()
    assert [q['id'] for q in public.get('/api/works/W09').json()['quotes']] == ['Q-W09-01']


def test_quotes_unicode_codepoints_and_reject_invalid_spans(loaded_db, tmp_path):
    with connect(loaded_db, readonly=True) as db:
        text = db.execute("SELECT text FROM segment WHERE id='W17-v1-p1-s3'").fetchone()[0]
    start = text.index('金铁皆鸣')  # 前面有两个非 BMP 汉字，不能按 UTF-16 长度偏移。
    payload = {'revision': 1, 'quotes': [{
        'id': 'unicode-span', 'work_version_id': 'W17-v1', 'text': '金铁皆鸣',
        'selection_note': '仅用于码点边界测试', 'anchors': [{
            'segment_id': 'W17-v1-p1-s3', 'start_offset': start, 'end_offset': start + 4}]}]}
    candidate = tmp_path / 'quotes.json'
    candidate.write_text(json.dumps(payload), encoding='utf-8')
    assert apply_quotes(loaded_db, candidate)['quotes_added'] == 1
    payload['quotes'][0]['anchors'][0]['start_offset'] += 2
    payload['quotes'][0]['anchors'][0]['end_offset'] += 2
    candidate.write_text(json.dumps(payload), encoding='utf-8')
    with pytest.raises(PackageError, match='不一致'):
        apply_quotes(loaded_db, candidate)
    payload['quotes'][0]['work_version_id'] = 'W09-v1'
    candidate.write_text(json.dumps(payload), encoding='utf-8')
    with pytest.raises(PackageError, match='不属于指定版本'):
        apply_quotes(loaded_db, candidate)


def test_quotes_preserve_manual_edits_and_atomic_validation(loaded_db, tmp_path):
    payload = json.loads(DEFAULT_INPUT.read_text())
    payload['quotes'][-1]['anchors'][0]['end_offset'] = 9999
    candidate = tmp_path / 'bad-quotes.json'
    candidate.write_text(json.dumps(payload), encoding='utf-8')
    with pytest.raises(PackageError, match='超出'):
        apply_quotes(loaded_db, candidate)
    with connect(loaded_db) as db:
        assert db.execute('SELECT count(*) FROM work_quote').fetchone()[0] == 0
    apply_quotes(loaded_db)
    with connect(loaded_db) as db:
        db.execute("UPDATE work_quote SET selection_note='人工调整' WHERE id='Q-W01-01'")
        db.commit()
    with pytest.raises(PackageError, match='拒绝覆盖'):
        apply_quotes(loaded_db)
