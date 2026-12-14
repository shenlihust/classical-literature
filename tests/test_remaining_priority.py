import copy
import json

import pytest

from classical_literature import remaining_priority
from classical_literature.importer import digest


def test_selected_texts_keep_source_boundaries_and_aliases():
    data = json.loads(remaining_priority.FILE.read_text())
    works = {row['title']: row for row in data['works']}
    assert len(data['people']) == 30 and len(works) == 32
    assert '其二' not in '\n'.join(works['山园小梅·众芳摇落独暄妍']['body'])
    assert '十数年来国事乖' not in ''.join(works['湖州歌·北望燕云不尽头']['body'])
    assert '目断东西四百州' in ''.join(works['湖州歌·北望燕云不尽头']['body'])
    assert works['人月圆·山中书事']['form'] == '散曲'
    assert '寒衣针线密' in ''.join(works['岁暮到家']['body'])
    assert '倚闾勿盼望' not in ''.join(works['岁暮到家']['body'])
    for row in works.values():
        assert digest('\n'.join(row['body']).encode()) == row['source']['body_sha256']
    people = {p['name']: p for p in data['people']}
    assert '周树人' in people['鲁迅']['aliases']
    assert '黄仲则' in people['黄景仁']['aliases']


def test_preflight_rejects_unpinned_source_and_wrong_attribution():
    data = json.loads(remaining_priority.FILE.read_text())
    altered = copy.deepcopy(data)
    altered['works'][0]['source']['url'] = 'https://example.com/'
    with pytest.raises(ValueError, match='not pinned'):
        remaining_priority.preflight(None, altered)
    altered = copy.deepcopy(data)
    altered['works'][0]['source']['source_header'] = '作者：别人'
    with pytest.raises(ValueError, match='attribution requires review'):
        remaining_priority.preflight(None, altered)
