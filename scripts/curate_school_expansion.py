"""把已核对的修正显式应用于候选；生成可重复导入的古代正文。"""
import copy
import csv
import hashlib
import json
import re

from crosscheck_school_texts import without_variant_notes
from prepare_school_expansion import COLLECTIVE, OUT, plain


def main():
    candidate = json.loads((OUT / "candidates.json").read_text())
    checks = {r['key']: r for r in json.loads((OUT / "crosscheck.json").read_text())["records"]}
    refs = json.loads((OUT / "supplements.json").read_text())
    rows = list({r['key']: r for r in candidate['works']}.values())
    hints = {r['key']: r['kind_hint'] for r in candidate['works'] if r.get('kind_hint')}
    prose_titles = {'论语十二章', '登泰山记', '前赤壁赋', '师说', '劝学', '谏太宗十思疏',
                    '与妻书', '六国论', '阿房宫赋', '答司马谏议书', '子路、曾皙、冉有、公西华侍坐',
                    '促织', '谏逐客书', '鸿门宴', '烛之武退秦师', '庖丁解牛', '齐桓晋文之事',
                    '大学之道', '人皆有不忍人之心', '老子四章', '五石之瓠', '兼爱', '屈原列传',
                    '苏武传(节选)', '五代史伶官传序', '过秦论·上篇', '兰亭集序', '石钟山记',
                    '种树郭橐驼传', '归去来兮辞·并序', '项脊轩志', '陈情表', '滕王阁序',
                    '送东阳马生序(节选)', '生于忧患，死于安乐', '黄冈竹楼记'}
    ci_tunes = {'永遇乐', '鹊桥仙', '虞美人', '声声慢', '念奴娇', '桂枝香', '江城子', '扬州慢', '望海潮', '临江仙', '木兰花'}
    output = []
    for source in rows:
        row = copy.deepcopy(source)
        title = row['title']
        row['kind_hint'] = (row.get('kind_hint') if row.get('kind_hint') != '诗词' else None) or hints.get(row['key']) or (
            '文' if title in prose_titles else '词' if title.split('·')[0] in ci_tunes else
            '曲' if title in {'惊梦·皂罗袍', '杂剧·感天动地窦娥冤'} else '诗')
        if row['kind_hint'] == '诗词':
            row['kind_hint'] = '文' if title in prose_titles else '词' if title.split('·')[0] in ci_tunes else '诗'
        check = checks[row['key']]
        row['editorial_note'] = "第三方正文候选，已进行结构和部分异文核对，仍待人工终审。"
        row['crosscheck'] = check
        if title in {'木兰诗', '长恨歌', '琵琶行', '归去来兮辞·并序', '正气歌', '扬州慢·淮左名都'}:
            ref = check['reference']
            row['body'] = [ref['body']]
            row['source_url'] = ref['source_url']
            row['source_index'] = ref['source_index']
            row['editorial_note'] += "依据交叉底本补齐原文/序。"
            if title == '琵琶行':
                row['title'] = '琵琶行（并序）'
        if title == '伯牙鼓琴':
            row['body'] = ['伯牙鼓琴，锺子期听之。方鼓琴而志在太山，锺子期曰："善哉乎鼓琴，巍巍乎若太山。"少选之间而志在流水，锺子期又曰："善哉乎鼓琴，汤汤乎若流水。"锺子期死，伯牙破琴绝弦，终身不复鼓琴，以为世无足复为鼓琴者。']
            row['source_url'] = 'https://lywgyxx.szftedu.cn/xkjc/yw/202209/U020220910607209595293.pdf'
            row['editorial_note'] = '校正候选误配的《劝学》正文；据六年级上册《文言文二则》原文转录。'
            row['crosscheck'] = None
        if title == '书湖阴先生壁':
            row['title'] = '书湖阴先生壁·其二'
            first = copy.deepcopy(row)
            first.update(title='书湖阴先生壁·其一', body=[check['reference']['body'].split('\n\n')[0]], source_url=check['reference']['source_url'])
            output.append(first)
        if title == '四时田园杂兴·其三十一':
            row['body'] = ['昼出耘田夜绩麻，村庄儿女各当家。童孙未解供耕织，也傍桑阴学种瓜。']
            row['source_url'] = 'https://lywgyxx.szftedu.cn/xkjc/yw/202209/U020220910607776914733.pdf'
            row['editorial_note'] = '校正夜织麻为夜绩麻，并恢复标点。'
        if title == '石灰吟':
            row['body'] = ['千锤万凿出深山，烈火焚烧若等闲。粉骨碎身浑不怕，要留清白在人间。']
            row['editorial_note'] = '采用候选版本一；未将版本二重复拼入正文。'
        if title == '墨梅':
            row['body'] = ['我家洗砚池头树，朵朵花开淡墨痕。不要人夸好颜色，只留清气满乾坤。']
            row['editorial_note'] = '采用课标开头池头树版本；池边树、吾家等为其他传本异文。'
        if title == '古人谈读书':
            parts = [('论语读书三则', '《论语》', '先秦', row['body'][:3]),
                     ('读书有三到', '朱熹', '南宋', row['body'][4:8]),
                     ('读书须有志有识有恒', '曾国藩', '清', row['body'][9:14])]
            for name, author, dynasty, body in parts:
                part = copy.deepcopy(row)
                part.update(title=name, author=author, dynasty=dynasty, body=body, collective=author=='《论语》', editorial_note='拆分合编课文，分别署名；未将论语和曾国藩段落误署给朱熹。')
                output.append(part)
            continue
        if title == '铁杵成针':
            row.update(author='祝穆', dynasty='南宋', editorial_note='据《方舆胜览》卷五十三；校正候选误署郑之珍。')
        if title == '司马光':
            row.update(author='《宋史》', dynasty='元', collective=True)
        if title == '囊萤夜读':
            row.update(author='《晋书》', dynasty='唐', collective=True)
        if title == '论语十二章':
            row.update(title='论语十二章（初中选章）', author='《论语》', dynasty='先秦', collective=True)
        if title == '狼':
            row['title'] = '狼三则·其二'
        output.append(row)
    for title in ['报任少卿书 / 报任安书', '上枢密韩太尉书']:
        ref = next(r for r in refs if r['title'] == title)
        if any(plain(ref['body']) == plain(''.join(r['body'])) for r in output):
            continue
        output.append({**ref, 'title': title.split(' / ')[-1], 'body': [ref['body']], 'collective': False,
                       'kind_hint': '文', 'editorial_note': '补录交叉底本全文，非只录课标背诵段落。'})
    manual = json.loads((OUT / 'manual-texts.json').read_text())
    for source in manual['works']:
        output.append({'source_url': manual['source_url'], 'collective': source['author'].startswith('《'),
                       'editorial_note': manual['note'], **source})
    seen, curated = set(), []
    for row in output:
        # 去掉现代行内异文说明和读音标注，不将它们伪装成古代原文。
        text = without_variant_notes(''.join(row['body']))
        text = re.sub(r'[（(][a-zA-Zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜü\s]+[)）]', '', text)
        text = re.sub(r'\s+', '', text)
        row['body'] = re.findall(r'.+?(?:[。！？][”\"]?|$)', text)
        row['collective'] = row.get('collective', row['author'] in COLLECTIVE)
        row['key'] = hashlib.sha256((row['author']+'\n'+plain(text)).encode()).hexdigest()[:20]
        if row['key'] not in seen:
            seen.add(row['key'])
            curated.append(row)
    (OUT / 'curated.json').write_text(json.dumps({'works': curated, 'sources': candidate['sources'], 'checked_on': '2026-10-25'}, ensure_ascii=False, indent=2)+'\n')
    coverage = []
    for path in OUT.glob('curriculum-*-2025.tsv'):
        for entry in csv.DictReader(path.open(), delimiter='\t'):
            # This audit checks openings, not editorial certification of every glyph.
            matched_parts = [[r['key'] for r in curated if i in plain(''.join(r['body']))]
                             for i in entry['incipit'].split('|')]
            matches = sorted({key for part in matched_parts for key in part}) if all(matched_parts) else []
            coverage.append({'checklist': path.name, **entry, 'candidate_keys': matches, 'state': 'opening_matched' if matches else 'needs_review'})
    (OUT / 'coverage.json').write_text(json.dumps(coverage, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({'works': len(curated), 'missing_openings': [r['title'] for r in coverage if not r['candidate_keys']]}, ensure_ascii=False))


if __name__ == '__main__':
    main()
