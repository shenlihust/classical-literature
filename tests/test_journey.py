import pytest
from fastapi.testclient import TestClient

from classical_literature.app import create_app
from classical_literature.db import connect
from classical_literature.journey import apply_journey
from classical_literature.life_context import apply_life_context
from classical_literature.validation import PackageError


def test_journey_links_order_visibility_and_reuse(loaded_db):
    apply_life_context(loaded_db)
    assert apply_journey(loaded_db) == {'sites': 16, 'stops': 27}
    assert apply_journey(loaded_db)['stops'] == 27
    client = TestClient(create_app(loaded_db, preview=True), base_url='http://127.0.0.1')
    data = client.get('/api/authors/P01/journey').json()
    stops = data['stops']
    assert len(stops) == 27
    assert [s['year'] for s in stops] == sorted(s['year'] for s in stops)
    assert [s['id'] for s in stops if s['event_id'] == 'TL012'] == ['登州', '汴京']
    assert next(s for s in stops if s['id'] == '庐山')['creation']['work_id'] == 'W08'
    assert next(s for s in stops if s['id'] == '儋州')['modern_label'] == '海南儋州中和镇'
    huangzhou = [s for s in stops if s['id'] == '黄州']
    assert {'W10', 'W11'} <= {w['id'] for s in huangzhou for w in s['event']['works']}
    assert 'TL020' in {e['id'] for e in data['unmapped_events']}
    assert client.get('/api/authors/P02/journey').json()['stops'] == []
    assert client.get('/api/authors/missing/journey').status_code == 404
    public = TestClient(create_app(loaded_db), base_url='http://127.0.0.1')
    assert public.get('/api/authors/P01/journey').status_code == 404
    with connect(loaded_db) as db:
        db.execute("UPDATE person SET status='published' WHERE id='P01'")
        db.execute("UPDATE author_profile SET status='published' WHERE person_id='P01'")
        db.commit()
    assert public.get('/api/authors/P01/journey').json()['stops'] == []


def test_journey_refuses_manual_overwrite(loaded_db):
    apply_life_context(loaded_db)
    apply_journey(loaded_db)
    with connect(loaded_db) as db:
        db.execute("UPDATE journey_site SET latitude=20 WHERE id='儋州'")
        db.commit()
    with pytest.raises(PackageError, match='拒绝覆盖'):
        apply_journey(loaded_db)
