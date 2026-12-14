"""离线样本一致性检查；不连接数据库，不导入或发布内容。"""
import json
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def han(c):
    # 包含扩展区，例如《秋声赋》的𫓩；偏移按Unicode码点，不按UTF-16单元。
    return unicodedata.name(c, '').startswith('CJK UNIFIED IDEOGRAPH')


def read(name):
    return json.loads((ROOT / name).read_text())


def unique(rows, key='id'):
    values = [r[key] for r in rows]
    assert len(values) == len(set(values)), (key, values)


sources = read('sources.json')['sources']
unique(sources)
source_ids = {s['id'] for s in sources}
people = read('people.json')
unique(people['persons'])
persons = {p['id']: p for p in people['persons']}
expected_ids = {f'W{i:02}' for i in range(1, 21)}
assert {p.stem for p in ROOT.glob('W*.json')} == expected_ids
works = [read(f'{wid}.json') for wid in sorted(expected_ids)]
authors = {p['id']: p for p in persons.values() if p['author_profile']}
assert len(authors) == 10 and len(persons) == 11
segments = {}
han_count = sentence_count = teaching_count = title_han_count = 0
for w in works:
    assert w['script'] == 'Hans' and w['status'] == 'draft'
    assert set(w['author_ids']) <= persons.keys()
    assert w['version']['primary_source_id'] in source_ids
    assert set(w['version']['supporting_source_ids']) <= source_ids
    assert w['id'] in expected_ids
    assert w['proofreading']['status'] == 'completed'
    assert w['proofreading']['reviewer_kind'] == 'ai'
    assert w['proofreading']['publication_status'] == 'unpublished'
    assert set(w['proofreading']['source_ids']) <= source_ids
    unique(w['segments'])
    ss = {s['id']: s for s in w['segments']}
    segments.update(ss)
    parents = [s for s in w['segments'] if s['parent_id'] is None and s['kind'] != 'title']
    titles = [s for s in w['segments'] if s['kind'] == 'title']
    assert len(titles) == 1 and titles[0]['text'] == w['title']
    assert '\n'.join(s['text'] for s in parents) == w['version']['display_text']
    for p in parents:
        children = [s for s in w['segments'] if s['parent_id'] == p['id']]
        assert ''.join(s['text'] for s in children) == p['text']
    for s in ss.values():
        assert s['version_id'] == w['version']['id']
        if s['parent_id']:
            assert s['parent_id'] in ss and ss[s['parent_id']]['parent_id'] is None
    unique(w['pronunciations'], 'segment_id')
    assert {p['segment_id'] for p in w['pronunciations']} == {s['id'] for s in ss.values() if s['kind'] in ('sentence', 'title')}
    for p in w['pronunciations']:
        text = ss[p['segment_id']]['text']
        expected = [(i, c) for i, c in enumerate(text) if han(c)]
        assert [(t['start'], t['char']) for t in p['tokens']] == expected
        for t in p['tokens']:
            assert t['end'] == t['start'] + 1
            assert text[t['start']:t['end']] == t['char']
            assert t['reading'] and all(c.isalpha() and not han(c) for c in t['reading'])
        if ss[p['segment_id']]['kind'] == 'title':
            title_han_count += len(p['tokens'])
        else:
            han_count += len(p['tokens'])
            sentence_count += 1
    unique(w['teaching'])
    translated = set()
    for t in w['teaching']:
        assert t['status'] == 'draft' and t['method'] in {'ai_authored', 'ai_synthesized_from_chinese_references'}
        assert t['content'] and t['anchors']
        for a in t['anchors']:
            text = ss[a['segment_id']]['text']
            assert 0 <= a['start'] < a['end'] <= len(text)
            if t['kind'] == 'annotation':
                assert text[a['start']:a['end']] == t['term']
            if t['kind'] == 'translation':
                translated.add(a['segment_id'])
        teaching_count += 1
    assert translated == {s['id'] for s in ss.values() if s['kind'] == 'sentence'}

for p in persons.values():
    assert set(p['source_ids']) <= source_ids
    for field in ('birth', 'death'):
        d = p[field]
        if d:
            assert d['year_min'] <= d['year_max'] and d['source_id'] in source_ids
    if p['birth'] and p['death']:
        assert p['birth']['year_max'] <= p['death']['year_min']
    if p['author_profile']:
        actual = {w['id'] for w in works if p['id'] in w['author_ids']}
        assert actual == set(p['author_profile']['representative_work_ids']) and actual
        assert p['name_pinyin'] and p['dynasty']
        assert p['author_profile']['biography'] and p['author_profile']['style_note']
        assert p['author_profile']['style_method'] == 'editorial_interpretation'
        assert len([e for e in people['events'] if p['id'] in e['person_ids']]) >= 2
    for evidence in p.get('fact_evidence', []):
        assert evidence['source_id'] in source_ids and evidence['alternative_source_id'] in source_ids
relation_keys = set()
for r in people['relations']:
    a, b = r['from_person_id'], r['to_person_id']
    assert a in persons and b in persons and a != b
    if not r['directed']:
        assert a < b
    key = (a, b, r['type'])
    assert key not in relation_keys
    relation_keys.add(key)
    assert r['evidence'] and all(e['source_id'] in source_ids and e['locator'] for e in r['evidence'])
for e in people['events']:
    assert set(e['person_ids']) <= persons.keys() and set(e['source_ids']) <= source_ids
    assert e['date']['source_id'] in source_ids
    assert e['date']['month'] is None and e['date']['day'] is None
    for evidence in e.get('evidence', []):
        assert evidence['source_id'] in source_ids and evidence['locator']

b = read('boundary-cases.json')
assert b['test_only'] and not b['publication_allowed']
for c in b['age_cases']:
    p, year = persons[c['person_id']], c['year']
    born, died = p['birth'], p['death']
    state, age = 'unknown', None
    if died and year > died['year_max']:
        state = 'deceased'
    elif born and year < born['year_min']:
        state = 'not_born'
    elif born and died:
        age = year - born['year_min']
        state = 'death_year_uncertain' if year == died['year_min'] else 'alive'
    assert {'state': state, 'approx_age': age} == c['expected']
synthetic = {p['id']: p for p in b['synthetic_persons']}
assert len(synthetic) == 2 and len({p['name'] for p in synthetic.values()}) == 1
rc = b['range_age_case']
birth = synthetic[rc['person_id']]['birth']
assert [rc['year'] - birth['year_max'], rc['year'] - birth['year_min']] == rc['expected_range']
assert b['conflicting_birth_facts']['adopted'] is None
assert len({(r['from'], r['to'], r['type']) for r in b['multiple_relations']}) == 2
assert not any({r['from_person_id'], r['to_person_id']} == set(b['contemporary_without_relation']['persons']) for r in people['relations'])
seen, entities = set(), set()
for c in b['idempotency_cases']:
    key = (c['source'], c['revision'], c['record_key'], c['hash'])
    entity = (c['source'], c['record_key'])
    action = 'reuse' if key in seen else ('new_candidate_keep_reviewed' if entity in entities else 'create')
    assert action == c['expected_action']
    seen.add(key)
    entities.add(entity)

m = read('media-cases.json')
assert m['test_only'] and not m['publication_allowed']
assets = {a['id']: a for a in m['assets']}
assert all(not a['files'] and a['lifecycle_status'] == 'placeholder' for a in assets.values())
cases = {c['id']: c for c in m['cases']}
assert len(cases) == 12
all_links = []
for c in m['cases']:
    links = sum((c.get(table, []) for table in ('work_media', 'person_media', 'article_media')), [])
    all_links.extend(links)
    if 'expected_count' in c:
        assert len(links) == c['expected_count']
    for link in links:
        assert link['asset_id'] in assets and link['caption'] and link['alt_text']
        assert 0 <= link['focal_x'] <= 1 and 0 <= link['focal_y'] <= 1
        if 'work_id' in link:
            assert link['work_id'] in {w['id'] for w in works}
        if 'person_id' in link:
            assert link['person_id'] in persons
        if 'article_id' in link:
            assert link['article_id'] == 'T01'
        if 'article_block_id' in link:
            assert link['article_block_id'] == 'B01' and link['article_revision'] == 1
        if 'segment_id' in link:
            assert segments[link['segment_id']]['version_id'] == link['work_version_id']
            assert link['work_version_id'].startswith(link['work_id'] + '-')
unique(all_links)
reuse = cases['M06']
assert reuse['work_media'][0]['asset_id'] == reuse['article_media'][0]['asset_id']
assert reuse['work_media'][0]['caption'] != reuse['article_media'][0]['caption']
positions = cases['M07']['work_media']
assert len({p['asset_id'] for p in positions}) == 1 and len({p['segment_id'] for p in positions}) == 2
for state in ('before', 'after'):
    assert sum(x['status'] == 'published' for x in cases['M08'][state]) == 1
assert sum(x['status'] == 'published' for x in cases['M08']['rejected_state']) > 1
assert cases['M09']['old_segment_id'] in segments and cases['M09']['mapping_status'] == 'unresolved'
assert cases['M09']['after_link_status'] == 'needs_review' and not cases['M09']['expected_visible']
assert 'AI 生成' in cases['M10']['person_media'][0]['caption']
files = cases['M11']['file_plans']
assert files[1]['parent_file_id'] == files[0]['id'] and files[0]['asset_id'] == files[1]['asset_id']
assert all(f['storage_key'] is None and f['status'] == 'planned' for f in files)
withdrawal = cases['M12']
assert set(withdrawal['affected_link_ids']) == {l['id'] for l in all_links if l['asset_id'] == withdrawal['asset_id']}
assert withdrawal['after_lifecycle_status'] == 'withdrawn' and not withdrawal['expected_visible']
assert withdrawal['expected_text_retained'] and not withdrawal['expected_physical_delete']
raw = read('source-texts.private.json')
assert not raw['publication_allowed']
unique(raw['records'], 'source_id')
assert {r['source_id'] for r in raw['records']} == {w['version']['primary_source_id'] for w in works}
assert all(r['text'] and r['access_scope'] == 'backstage_only' for r in raw['records'])
print(json.dumps({'result': 'PASS', 'works': len(works), 'paragraphs': sum(s['parent_id'] is None and s['kind'] != 'title' for s in segments.values()), 'sentences': sentence_count, 'body_han_pinyin_pairs': han_count, 'title_han_pinyin_pairs': title_han_count, 'teaching_items': teaching_count, 'authors': len(authors), 'persons': len(persons), 'sources': len(sources), 'relations': len(people['relations']), 'events': len(people['events']), 'media_scenarios': len(cases), 'age_cases': len(b['age_cases']), 'scope': 'offline consistency, not scholarly certification'}, ensure_ascii=False, indent=2))
