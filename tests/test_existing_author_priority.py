import copy
import json

import pytest

from classical_literature import existing_author_priority as batch
from classical_literature.importer import digest

EXCERPT = '宋有富人，天雨墙坏。其子曰：“不筑，必将有盗。”其邻人之父亦云。暮而果大亡其财，其家甚智其子，而疑邻人之父。'


class ReadOnlyDatabase:
    def __init__(self, text=EXCERPT, extra=()):
        self.text = text
        self.extra = extra

    def execute(self, query, params=()):
        if 'SELECT p.id FROM person' in query:
            class Result(list):
                def fetchall(self):
                    return self
            return Result([(params[0],)])
        if 'SELECT w.id,w.display_title' in query:
            return [{'id': batch.EXCERPT, 'display_title': '智子疑邻',
                     'display_text': self.text, 'authors': '韩非'}, *self.extra]
        raise AssertionError(query)


def test_reviewed_excerpt_overlap_is_specific_and_stays_separate(monkeypatch):
    data = json.loads(batch.FILE.read_text())

    def prepare(db, ordinary):
        names = {w['author']: w['author'] for w in ordinary['works']}
        selected = [('P1-' + digest(w['title'].encode())[:20], w) for w in ordinary['works']]
        decisions = [{'title': w['title'], 'state': 'selected', 'work_id': wid} for wid, w in selected]
        return names, [], selected, decisions

    monkeypatch.setattr(batch, 'prepare', prepare)
    _, _, selected, decisions = batch.preflight(ReadOnlyDatabase(), data)
    assert len(selected) == 12
    assert next(d for d in decisions if d['title'] == '韩非子·说难')['approved_overlap'] == batch.EXCERPT
    with pytest.raises(ValueError, match='Reviewed excerpt changed'):
        batch.preflight(ReadOnlyDatabase(text=EXCERPT + '变'), data)
    other = {'id': 'other', 'display_title': '另一个重叠', 'display_text': EXCERPT, 'authors': '韩非'}
    with pytest.raises(ValueError, match='Unreviewed text overlap'):
        batch.preflight(ReadOnlyDatabase(extra=[other]), data)


def test_selection_boundaries_and_pinned_sources():
    data = json.loads(batch.FILE.read_text())
    rows = {w['title']: w for w in data['works']}
    assert len(rows) == 12 and not data['people']
    assert rows['梧桐雨·第四折']['body'][0].startswith('〔高力士上，云〕')
    assert rows['梧桐雨·第四折']['body'][-1].startswith('【黄钟煞】')
    assert rows['上林赋·节选']['body'][0].startswith('亡是公听然而笑曰')
    assert len(rows['红楼梦·金陵十二钗正册判词·钗黛']['body']) == 2
    assert '我手写我口' in rows['杂感·大块凿混沌']['body'][0]
    for row in rows.values():
        assert digest('\n'.join(row['body']).encode()) == row['source']['body_sha256']
        assert row['source']['url'].endswith(str(row['source']['revision']))
        assert row['attribution_source']['url'].endswith(str(row['attribution_source']['revision']))
    altered = copy.deepcopy(data)
    altered['works'][0]['source']['url'] = 'https://example.org/'
    with pytest.raises(ValueError, match='Source revision mismatch'):
        batch.preflight(None, altered)
