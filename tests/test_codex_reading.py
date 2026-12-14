import json
import shutil

import pytest

from classical_literature.codex_reading import DIRECTORY, import_codex_readings
from classical_literature.db import connect
from classical_literature.featured_expansion import import_featured
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, import_school, snapshot

PILOT = ['SCH-0e5825bc2dd8ee27608e', 'SCH-955df88468a89c879bbe', 'SCH-a182fdf24ce2f2be5307']


def test_codex_generation_is_additive_licensed_and_repeatable(loaded_db, tmp_path):
    import_school(loaded_db)
    import_featured(loaded_db)
    files = []
    for wid in PILOT:
        target = tmp_path/(wid+'.json')
        shutil.copyfile(DIRECTORY/target.name, target)
        files.append(target)
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
        old = {r['id']: dict(r) for r in db.execute('SELECT * FROM teaching_content')}
    invalid = json.loads(files[0].read_text())
    invalid['canonical_body_sha256'] = '0'*64
    bad = tmp_path/'wrong-original.json'
    bad.write_text(json.dumps(invalid))
    with pytest.raises(ValueError, match='another original/version'):
        import_codex_readings(loaded_db, files=[bad])
    assert import_codex_readings(loaded_db, files=files, dry_run=True)['works_updated'] == 3
    with connect(loaded_db, readonly=True) as db:
        assert snapshot(db) == before
        assert {r['id']: dict(r) for r in db.execute('SELECT * FROM teaching_content')} == old
    applied = import_codex_readings(loaded_db, files=files)
    assert applied['works_updated'] == 3
    assert import_codex_readings(loaded_db, files=files)['packages_reused'] == 3
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        for wid in PILOT:
            work = Catalog(db, preview=True).work(wid)
            assert work['annotations'] and work['backgrounds'] and work['appreciations']
            assert all(p['translations'] for p in work['paragraphs'])
            assert work['reading_sources'][0]['license_note'] == 'CC-BY-SA-4.0'
            assert 'Codex' in work['reading_sources'][0]['title']
            assert Catalog(db).work(wid) is None
        after = {r['id']: dict(r) for r in db.execute('SELECT * FROM teaching_content')}
        assert all(after[k] == v for k, v in old.items())
    invalid = json.loads(files[0].read_text())
    invalid['appreciation'] += 'changed'
    files[0].write_text(json.dumps(invalid))
    with pytest.raises(ValueError, match='Previously imported Codex reading changed'):
        import_codex_readings(loaded_db, files=files)
