import json

import pytest

from classical_literature.author_expansion import import_authors
from classical_literature.db import connect
from classical_literature.featured_expansion import import_featured
from classical_literature.reading_expansion import DIRECTORY, import_reading
from classical_literature.reading_licenses import register_reading_licenses
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, import_school, snapshot


def test_reading_supplements_preserve_text_and_render_translation_once(loaded_db, tmp_path):
    import_school(loaded_db)
    import_featured(loaded_db)
    import_authors(loaded_db)
    expected = sum(len(json.loads(f.read_text())['works']) for f in DIRECTORY.glob('*.json'))
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
        old_teaching = [dict(r) for r in db.execute('SELECT * FROM teaching_content ORDER BY id')]
    assert import_reading(loaded_db, dry_run=True)['works_updated'] == expected
    with connect(loaded_db, readonly=True) as db:
        assert snapshot(db) == before
        assert [dict(r) for r in db.execute('SELECT * FROM teaching_content ORDER BY id')] == old_teaching
    result = import_reading(loaded_db)
    assert result['works_updated'] == expected
    assert import_reading(loaded_db)['items_added'] == 0
    assert register_reading_licenses(loaded_db)['documents_added'] == 26
    assert register_reading_licenses(loaded_db)['reading_license_links_added'] == 0
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        catalog = Catalog(db, preview=True)
        summary = catalog.works(q='终南别业')['items'][0]
        work = catalog.work(summary['id'])
        assert len(work['full_translations']) == 1
        assert all(not p['translations'] for p in work['paragraphs'])
        assert work['backgrounds'] and work['appreciations'] and work['annotations']
        assert work['reading_sources'][0]['license_note'] == 'CC-BY-SA-4.0'
        notes = {n['id'] for n in work['annotations']}
        anchored = {nid for p in work['paragraphs'] for s in p['sentences'] for u in s['units'] for nid in u['notes']}
        assert notes == anchored
        assert Catalog(db).work(summary['id']) is None
    # An invalid note must roll back the whole new package, rather than leave a partial supplement.
    invalid = {'title': 'invalid reading', 'method': 'ai_original_reading', 'works': [
        {'author': '杜甫', 'title': '蜀相', 'incipit': '丞相祠堂何处寻',
         'translation': 'validation fixture', 'annotations': [{'term': '正文中不存在的词', 'content': 'invalid'}]}]}
    (tmp_path/'invalid.json').write_text(json.dumps(invalid))
    with pytest.raises(ValueError, match='Annotation not in original'):
        import_reading(loaded_db, directory=tmp_path)
    with connect(loaded_db, readonly=True) as db:
        assert not db.execute("SELECT id FROM source WHERE id='editorial:reading-expansion:invalid'").fetchone()
