import json

import pytest

from classical_literature.author_expansion import import_authors
from classical_literature.db import connect
from classical_literature.featured_expansion import import_featured
from classical_literature.open_reading import DEFAULT_FILE, import_open_reading
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, import_school, snapshot
from classical_literature.school_genres import correct_genres


def test_broad_author_catalog_is_additive_and_private(loaded_db, tmp_path):
    import_school(loaded_db)
    correct_genres(loaded_db)
    import_featured(loaded_db)
    # Re-running the school correction must not reclassify other packages sharing SCH ids.
    assert correct_genres(loaded_db)['changed_genres'] == 0
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
    result = import_authors(loaded_db)
    assert result['added_works'] == 2922
    assert result['authors_extended'] == 121
    assert import_authors(loaded_db)['status'] == 'reused'
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        preview = Catalog(db, preview=True)
        assert preview.works()['total'] == 3410
        assert Catalog(db).works()['total'] == 0
        for name, count in [('李清照', 52), ('苏轼', 276), ('陆游', 129), ('王维', 55)]:
            author = preview.authors(name)[0]
            assert len(preview.person(author['id'])['works']) == count
        assert preview.works(q='荔枝图序', kind='prose')['total'] == 1
        assert preview.works(q='花非花', kind='ci')['total'] == 1
        teaching_before = db.execute('SELECT count(*) FROM teaching_content').fetchone()[0]
    assert import_open_reading(loaded_db, dry_run=True)['works_updated'] == 10
    with connect(loaded_db, readonly=True) as db:
        assert db.execute('SELECT count(*) FROM teaching_content').fetchone()[0] == teaching_before
    assert import_open_reading(loaded_db)['works_updated'] == 10
    assert import_open_reading(loaded_db)['status'] == 'reused'
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        row = json.loads(DEFAULT_FILE.read_text())['works'][0]
        work = Catalog(db, preview=True).work(row['work_id'])
        assert len(work['full_translations']) == 1
        source = work['reading_sources'][0]
        assert source['license_note'] == 'MIT'
        assert source['attribution'] == 'Copyright (c) 2026 古文观止 AI'
        assert source['version'] in source['url']
        assert Catalog(db).work(row['work_id']) is None
    invalid = json.loads(DEFAULT_FILE.read_text())
    invalid['works'][0]['source']['license'] = 'unspecified'
    file = tmp_path/'invalid-license.json'
    file.write_text(json.dumps(invalid))
    with pytest.raises(ValueError, match='license is not approved'):
        import_open_reading(loaded_db, file=file)
