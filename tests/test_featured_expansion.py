from classical_literature.db import connect
from classical_literature.featured_expansion import import_featured
from classical_literature.repository import Catalog
from classical_literature.school_expansion import assert_preserved, import_school, snapshot


def test_featured_supplement_rolls_back_preserves_and_is_idempotent(loaded_db):
    import_school(loaded_db)
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
    trial = import_featured(loaded_db, dry_run=True)
    assert trial['added_works'] == 116
    with connect(loaded_db, readonly=True) as db:
        assert snapshot(db) == before
    assert import_featured(loaded_db)['added_works'] == 116
    assert import_featured(loaded_db) == {'status': 'reused', 'canonical_rows_changed': 0}
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        preview = Catalog(db, preview=True)
        assert Catalog(db).works()['total'] == 0
        for name, count in [('李白', 60), ('杜甫', 61), ('白居易', 41)]:
            person = preview.authors(name)[0]
            assert len(preview.person(person['id'])['works']) == count
        for title, opening in [('侠客行', '赵客缦胡缨'), ('旅夜书怀', '细草微风岸'), ('观刈麦', '田家少闲月')]:
            matches = preview.works(q=title)['items']
            assert len(matches) == 1
            assert preview.work(matches[0]['id'])['display_text'].startswith(opening)
        assert preview.works(q='荔枝图序', kind='prose')['total'] == 1
        assert preview.works(q='花非花', kind='ci')['total'] == 1
