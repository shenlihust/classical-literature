"""完整核对现有作者的参考目录；不保存第三方现代简介、译文或赏析。"""
import concurrent.futures
import hashlib
import json
import math
import re
import time
from pathlib import Path
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup
from compare_featured_authors import fetch

from classical_literature.db import connect
from classical_literature.repository import Catalog

OUT = Path(__file__).resolve().parents[1] / 'data/editorial/author-coverage'


def directory_page(page):
    url = f'https://haitang.app/authors?page={page}'
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=40) as response:
                blob = response.read()
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(1+attempt)
    soup = BeautifulSoup(blob, 'html.parser')
    total = int(re.search(r'收录的\s*(\d+)\s*位作者', soup.get_text(' ', strip=True)).group(1))
    authors = []
    for a in soup.select('a[href^="/authors/"]'):
        heading = a.find('h3')
        if heading:
            spans = heading.find_all('span')
            authors.append({'name': spans[0].get_text(strip=True), 'dynasty': spans[1].get_text(strip=True).strip('[]'),
                            'id': a['href'].split('/')[-1]})
    return {'page': page, 'url': url, 'declared_total': total, 'authors': authors,
            'html_sha256': hashlib.sha256(blob).hexdigest()}


def author_catalog(task):
    name, aid = task
    destination = OUT / f'author-{aid}.json'
    if destination.exists():
        return json.loads(destination.read_text())
    first = fetch(name, aid, 1)
    pages = [first]
    for page in range(2, math.ceil(first['declared_total']/24)+1):
        pages.append(fetch(name, aid, page))
    works = [w for p in pages for w in p['works']]
    if len(works) != len({w['url'] for w in works}) or len(works) != first['declared_total']:
        raise ValueError('Incomplete author catalog: '+name)
    if not all(p['declared_total'] == len(works) for p in pages):
        raise ValueError('Reference changed during capture: '+name)
    result = {'author': name, 'id': aid, 'url': f'https://haitang.app/authors/{aid}',
              'complete_page': True, 'reference_count': len(works), 'reference_works': works,
              'pages': [{k: v for k, v in p.items() if k != 'works'} for p in pages]}
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    print(name, len(works), flush=True)
    return result


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    index_path = OUT/'reference-authors.json'
    if index_path.exists():
        index = json.loads(index_path.read_text())
    else:
        first = directory_page(1)
        assert len(first['authors']) == 24
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            pages = [first, *pool.map(directory_page, range(2, math.ceil(first['declared_total']/24)+1))]
        authors = [a for p in pages for a in p['authors']]
        assert len(authors) == len({a['id'] for a in authors}) == first['declared_total']
        index = {'checked_on': '2026-10-25', 'complete_page': True, 'authors': authors,
                 'pages': [{k: v for k, v in p.items() if k != 'authors'} for p in pages]}
        index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2)+'\n')
    with connect(readonly=True) as db:
        catalog = Catalog(db, preview=True)
        local = catalog.authors()
    rows, tasks = [], []
    for author in local:
        matches = [a for a in index['authors'] if a['name'] == author['display_name']]
        row = {'person_id': author['id'], 'author': author['display_name'], 'dynasty': author['dynasty'],
               'local_count': author['work_count'], 'reference_matches': matches}
        if author['display_name'] == '毛泽东':
            row['status'] = 'modern_catalog_only'
        elif len(matches) == 1:
            row['status'] = 'pending'
            tasks.append((author['display_name'], matches[0]['id']))
        else:
            row['status'] = 'no_exact_match' if not matches else 'ambiguous_author'
        rows.append(row)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(author_catalog, task): task for task in tasks}
        for future in concurrent.futures.as_completed(futures):
            name, aid = futures[future]
            row = next(r for r in rows if r['author'] == name)
            try:
                result = future.result()
                row.update(status='complete', reference_count=result['reference_count'],
                           reference_url=result['url'], catalog_file=f'author-{aid}.json')
            except Exception as error:
                row.update(status='failed', error=str(error))
                print('FAILED', name, str(error), flush=True)
    summary = {'checked_on': '2026-10-25', 'local_author_count': len(local), 'authors': rows}
    (OUT/'audit.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n')
    print('AUDIT', len(rows), {state: sum(r['status'] == state for r in rows) for state in {r['status'] for r in rows}}, flush=True)


if __name__ == '__main__':
    main()
