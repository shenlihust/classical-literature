import json

import pytest

from classical_literature.db import connect
from classical_literature.mao_catalog import correct_catalog_titles, import_additions
from classical_literature.repository import Catalog
from classical_literature.school_expansion import (
    DIRECTORY,
    assert_preserved,
    import_school,
    snapshot,
)
from classical_literature.school_genres import correct_genres


def test_additive_import_catalog_and_dynasty_visibility(loaded_db):
    with connect(loaded_db, readonly=True) as db:
        before = snapshot(db)
    result = import_school(loaded_db, dry_run=True)
    assert result['added_works'] > 300
    with connect(loaded_db, readonly=True) as db:
        assert snapshot(db) == before
    applied = import_school(loaded_db)
    assert applied['added_works'] == result['added_works']
    assert import_school(loaded_db) == {'status': 'reused', 'canonical_rows_changed': 0}
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        public, preview = Catalog(db), Catalog(db, preview=True)
        assert public.works()['total'] == 0
        assert public.authors() == []
        assert preview.works()['total'] == 20 + result['added_works']
        assert '宋' in preview.filters()['dynasty_groups']
        assert '南宋' not in preview.filters()['dynasty_groups']
        assert preview.works(q='木兰诗', dynasty='南北朝')['total'] == 1
        assert preview.works(q='木兰诗', dynasty='唐')['total'] == 0
        mao = db.execute("SELECT id FROM person WHERE display_name='毛泽东'").fetchone()[0]
        detail = preview.person(mao)
        assert len(detail['catalog_entries']) == 67
        assert detail['works'] == []
        assert public.person(mao) is None
        for title, opening in [('木兰诗', '唧唧复唧唧'), ('长恨歌', '汉皇重色思倾国'), ('伯牙鼓琴', '伯牙鼓琴')]:
            item = preview.works(q=title)['items'][0]
            work = preview.work(item['id'])
            assert work['display_text'].startswith(opening)
            assert work['paragraphs'][0]['sentences']
        assert len(preview.works(q='论语十二章')['items']) == 2
        assert preview.works(q='毛泽东')['total'] == 0
    correction = correct_genres(loaded_db)
    assert correction['changed_genres'] > 0
    assert correct_genres(loaded_db)['changed_genres'] == 0
    assert import_additions(loaded_db)['catalog_total'] == 78
    assert import_additions(loaded_db) == {'status': 'reused', 'added': 0}
    correct_catalog_titles(loaded_db)
    with connect(loaded_db, readonly=True) as db:
        assert_preserved(db, before)
        preview = Catalog(db, preview=True)
        assert preview.works(q='木兰诗', kind='poem')['total'] == 1
        assert preview.works(q='答司马谏议书', kind='prose')['total'] == 1
        assert preview.works(q='青玉案', kind='ci')['total'] == 1
        assert len(preview.person(mao)['catalog_entries']) == 78
        assert len([r for r in preview.person(mao)['catalog_entries'] if '读报' in r['title']]) == 4
        assert any(r['title'] == '蝶恋花·答李淑一' for r in preview.person(mao)['catalog_entries'])


def test_changed_package_never_overwrites(loaded_db, tmp_path):
    import_school(loaded_db)
    for name in ('curated.json', 'author-profiles.tsv', 'mao-catalog.json'):
        (tmp_path/name).write_bytes((DIRECTORY/name).read_bytes())
    data = json.loads((tmp_path/'curated.json').read_text())
    data['works'][0]['title'] = 'changed'
    (tmp_path/'curated.json').write_text(json.dumps(data))
    with pytest.raises(ValueError, match='immutable'):
        import_school(loaded_db, tmp_path)
