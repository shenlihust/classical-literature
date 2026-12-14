"""有据可查的地点与行迹；不根据事件标题推断到访地点。"""
import json

from .db import PROJECT_ROOT, connect
from .importer import insert
from .validation import require


def apply_journey(path=None):
    payload = json.loads((PROJECT_ROOT / 'data/editorial/sushi-journey.json').read_text())
    with connect(path) as db:
        db.begin_import()
        db.connection.exec_driver_sql((PROJECT_ROOT / 'db/updates/author-journey.sql').read_text())
        for site in payload['sites']:
            old = db.execute('SELECT * FROM journey_site WHERE id=?', (site['id'],)).fetchone()
            if old:
                require(dict(old) == site, '已有地图地点与编辑稿不一致，拒绝覆盖')
            else:
                insert(db, 'journey_site', **site)
        for index, stop in enumerate(payload['stops'], 1):
            row = dict(person_id='P01', sequence=index, status='draft', **stop)
            if row['event_id']:
                require(db.execute('SELECT 1 FROM event_person WHERE event_id=? AND person_id=?',
                                   (row['event_id'], row['person_id'])).fetchone(), '事件不属于作者')
            else:
                require(db.execute('SELECT 1 FROM work_life_context WHERE work_id=? AND person_id=?',
                                   (row['work_id'], row['person_id'])).fetchone(), '创作阶段不属于作者')
            old = db.execute('SELECT * FROM journey_stop WHERE person_id=? AND sequence=?',
                             ('P01', index)).fetchone()
            if old:
                require(dict(old) == row, '已有行迹与编辑稿不一致，拒绝覆盖')
            else:
                insert(db, 'journey_stop', **row)
        db.commit()
    return {'sites': len(payload['sites']), 'stops': len(payload['stops'])}


def journey(catalog, person):
    events = {e['id']: e for e in person['events']}
    works = {w['work_id']: w for w in person['creations']}
    stops = []
    for row in catalog.db.execute(f'''SELECT s.*,j.sequence,j.event_id,j.work_id
        FROM journey_stop j JOIN journey_site s ON s.id=j.site_id
        WHERE j.person_id=? AND {catalog.visible('j')} ORDER BY j.sequence''', (person['id'],)):
        r = dict(row)
        event = events.get(r['event_id'])
        work = works.get(r['work_id'])
        if not event and not work:
            continue
        r['event'] = event
        r['creation'] = work
        r['year'] = event['year_min'] if event else work['year_min']
        stops.append(r)
    mapped = {s['event_id'] for s in stops if s['event_id']}
    return {'stops': stops, 'unmapped_events': [e for e in person['events'] if e['id'] not in mapped]}
