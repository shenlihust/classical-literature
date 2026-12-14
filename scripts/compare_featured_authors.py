"""完整分页核对海棠三位名家目录；仅保存古代原文和篇目元数据。"""
import concurrent.futures
import hashlib
import json
import math
import re
from pathlib import Path
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

from classical_literature.db import connect
from classical_literature.repository import Catalog

OUT = Path(__file__).resolve().parents[1] / 'data/editorial/featured-authors'
AUTHORS = {'李白': '10041', '杜甫': '10035', '白居易': '10005'}


def fetch(name, aid, page):
    url = f'https://haitang.app/authors/{aid}?page={page}'
    request = Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urlopen(request, timeout=40) as response:
        blob = response.read()
    soup = BeautifulSoup(blob, 'html.parser')
    assert soup.h1.get_text(strip=True) == name
    heading = soup.find('h2', string='作品')
    total = int(re.search(r'(\d+)\s*首', heading.parent.get_text()).group(1))
    works = []
    for a in soup.select('a[href^="/works/"]'):
        title, content = a.find('h3'), a.select_one('[data-slot="card-content"] p')
        if title and content:
            works.append({'title': title.get_text(strip=True), 'author': name,
                          'body': content.get_text('\n', strip=True),
                          'url': 'https://haitang.app'+a['href'], 'author_page': url})
    return {'url': url, 'page': page, 'declared_total': total, 'works': works,
            'html_sha256': hashlib.sha256(blob).hexdigest()}


def main():
    report = []
    with connect(readonly=True) as db:
        catalog = Catalog(db, preview=True)
        local = {name: catalog.person(catalog.authors(name)[0]['id'])['works'] for name in AUTHORS}
    for name, aid in AUTHORS.items():
        first = fetch(name, aid, 1)
        pages = math.ceil(first['declared_total']/24)
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            rest = list(pool.map(lambda page: fetch(name, aid, page), range(2, pages+1)))
        all_pages = [first, *rest]
        works = [w for page in all_pages for w in page['works']]
        assert len(works) == len({w['url'] for w in works}) == first['declared_total'], name
        assert all(p['declared_total'] == first['declared_total'] for p in all_pages)
        report.append({'author': name, 'url': f'https://haitang.app/authors/{aid}',
                       'local_count': len(local[name]), 'local_works': local[name],
                       'reference_count': len(works), 'page_count': pages, 'complete_page': True,
                       'pages': [{k: v for k, v in p.items() if k != 'works'} for p in all_pages],
                       'reference_works': works})
        print(name, len(local[name]), len(works), pages, flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/'comparison.json').write_text(json.dumps({'checked_on': '2026-10-25', 'authors': report},ensure_ascii=False,indent=2)+'\n')


if __name__ == '__main__':
    main()
