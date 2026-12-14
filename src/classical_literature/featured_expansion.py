"""名家常见篇目补充；从完整目录中明确选篇，追加草稿并保留既有内容。"""
import argparse
import json
import uuid

from .db import PROJECT_ROOT, check_schema, connect
from .importer import Normalizer, digest, encode, insert, stable_id
from .school_expansion import DIRECTORY, assert_preserved, build_package, snapshot

SOURCE = 'curated:featured-classics:2026-10-25'
REPORT = PROJECT_ROOT / 'data/editorial/featured-authors/comparison.json'
# 显式选篇，不将对方网站总数当成本库应有总数。组诗与已有单首重叠者暂不引入。
SELECTION = {
    '李白': '侠客行|月下独酌四首|长干行|宣州谢朓楼饯别校书叔云|下终南山过斛斯山人宿置酒|听蜀僧濬弹琴|登金陵凤凰台|春夜宴从弟桃花园序|怨情|山中问答|春思|关山月|把酒问月|庐山谣寄卢侍御虚舟|金陵酒肆留别|长相思（其一）|长相思（其二）|赠孟浩然|夜泊牛渚怀古|玉阶怨|清平调（其一）|清平调（其二）|清平调（其三）|秋登宣城谢脁北楼|三五七言 / 秋风词|夏日山中|子夜吴歌 · 春歌|子夜吴歌 · 夏歌|子夜吴歌 · 秋歌|子夜吴歌 · 冬歌|江上吟|上李邕|南陵别儿童入京|山中与幽人对酌|客中行|越中览古|北风行|沙丘城下寄杜甫|访戴天山道士不遇|送友人入蜀',
    '杜甫': '饮中八仙歌|戏为六绝句|旅夜书怀|赠卫八处士|八阵图|佳人|兵车行|丽人行|哀江头|哀王孙|月夜|春宿左省|天末怀李白|奉济驿重送严公四韵|别房太尉墓|野望|登楼|宿府|阁夜|咏怀古迹（其一）|咏怀古迹（其二）|咏怀古迹（其三）|咏怀古迹（其四）|咏怀古迹（其五）|绝句二首（其二）|赠花卿|房兵曹胡马|春日忆李白|秋兴八首（其一）|北征|羌村三首|梦李白（其一）|梦李白（其二）|新婚别|前出塞九首（其六）|潼关吏|无家别|垂老别|新安吏|江村|自京赴奉先县咏怀五百字|孤雁|江汉|又呈吴郎|狂夫|南邻',
    '白居易': '夜雪|望月有感|后宫词|观游鱼|观刈麦|清明夜|重阳席上赋白菊|梦微之|山泉煎茶有怀|紫薇花/直中书省|白云泉|燕诗|邯郸冬至夜思家|花非花|长相思 · 汴水流|秋雨夜眠|八月十五日夜湓亭望月|江楼夕望招客|与梦得沽酒闲饮且约后期|南湖早春|琴茶|舟中读元九诗|奉和令公绿野堂种花|寒食野望吟|上阳白发人|荔枝图序|慈乌夜啼|遗爱寺|杜陵叟|新乐府 · 母别子',
}


def candidates(report):
    result = []
    for author in report['authors']:
        assert author['complete_page']
        assert len(author['reference_works']) == author['reference_count']
        for title in SELECTION[author['author']].split('|'):
            matches = [w for w in author['reference_works'] if w['title'] == title]
            if not matches or len({w['body'] for w in matches}) != 1:
                raise ValueError('Missing or ambiguous reference: ' + title)
            work = matches[0]
            body = [line.strip() for line in work['body'].splitlines() if line.strip()]
            if not body or '…' in work['body'] or '...' in work['body']:
                raise ValueError('Possibly truncated body: ' + title)
            kind = '文' if title in {'荔枝图序', '春夜宴从弟桃花园序'} else '词' if title in {'花非花', '长相思 · 汴水流'} else '诗'
            result.append({'key': digest((SOURCE+work['url']).encode())[:20],
                           'title': title, 'author': author['author'], 'dynasty': '唐',
                           'body': body, 'source_url': work['url'], 'collective': False,
                           'kind_hint': kind,
                           'editorial_note': '名家常见篇目补充；只采用古代原文，保留底本篇名及组诗范围。未复制现代译注赏析，尚待人工校读。'})
    return {'works': result}


def import_featured(path=None, *, dry_run=False):
    data = candidates(json.loads(REPORT.read_text()))
    fingerprint = digest(encode(data).encode())
    with connect(path) as db:
        check_schema(db)
        db.begin_import()
        previous = db.execute('SELECT fingerprint FROM imported_package WHERE source_id=?', (SOURCE,)).fetchone()
        if previous:
            if previous['fingerprint'] != fingerprint:
                raise ValueError('Immutable source package changed')
            return {'status': 'reused', 'canonical_rows_changed': 0}
        before = snapshot(db)
        package, ids, metadata, matched, (_, mao_sid, _) = build_package(db, DIRECTORY, data=data)
        # 此增量包不涉及现代作者目录；排除构包器附带的目录引用。
        package['sources.json']['sources'] = [s for s in package['sources.json']['sources'] if s['id'] != mao_sid]
        if package['people.json']['persons']:
            raise ValueError('Import school author profiles before this supplement')
        batch = str(uuid.uuid4())
        insert(db, 'source', id=SOURCE, name='李白杜甫白居易名篇补充', source_kind='editorial_package', access_method='local_files')
        insert(db, 'import_batch', id=batch, source_id=SOURCE, source_revision='v1', status='running')
        records = {}
        for name, payload in package.items():
            value = encode(payload)
            rid = stable_id('featured-record', name, digest(value.encode()))
            insert(db, 'source_record', id=rid, batch_id=batch, source_id=SOURCE, source_revision='v1', record_key=name,
                   payload=value, sha256=digest(value.encode()), byte_size=len(value.encode()), parse_status='valid')
            insert(db, 'import_batch_record', batch_id=batch, source_record_id=rid, action='captured')
            records[name] = rid
        normalizer = Normalizer(db, package, records, work_ids=ids, package_source=SOURCE)
        normalizer.sources_and_texts()
        normalizer.works()
        for wid, values in metadata.items():
            for dimension, name in values.items():
                tid = stable_id(dimension, name)
                db.execute('INSERT INTO taxonomy_term(id,dimension,name,aliases,applicable_kinds,definition) VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING',
                           (tid, dimension, name, '', 'poem,ci,prose', '作者署名与成文年代。'))
                insert(db, 'work_term', work_id=wid, term_id=tid, origin='editorial', review_status='ai_reviewed')
            actual = db.execute('SELECT display_text FROM work_version WHERE id=?', (wid+':v1',)).fetchone()[0]
            rebuilt = '\n'.join(r[0] for r in db.execute("SELECT text FROM segment WHERE work_version_id=? AND kind='paragraph' ORDER BY ordinal", (wid+':v1',)))
            if actual != rebuilt or actual != package[wid+'.json']['version']['display_text']:
                raise ValueError('Text roundtrip mismatch: '+wid)
        assert_preserved(db, before)
        summary = {'status': 'dry_run' if dry_run else 'applied', 'added_works': len(ids),
                   'reused_existing': len(matched)-len(ids), 'existing_rows_preserved': True}
        insert(db, 'imported_package', source_id=SOURCE, applied_batch_id=batch, fingerprint=fingerprint)
        db.execute("UPDATE import_batch SET status='applied',summary=?,finished_at=CURRENT_TIMESTAMP WHERE id=?", (encode(summary), batch))
        db.check_constraints()
        db.rollback() if dry_run else db.commit()
        return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    print(json.dumps(import_featured(dry_run=parser.parse_args().dry_run), ensure_ascii=False))
