"""从全部已核对作者目录整理公版诗文增量，显式记录重复、组篇与长篇章回。"""
import difflib
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from opencc import OpenCC

from classical_literature.db import connect
from classical_literature.school_genres import CI, PROSE, QU

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'data/editorial/author-coverage'
CC = OpenCC('t2s')
TUNES = CI | set('''三台|三部乐|一丛花|一萼红|一斛珠|一络索|一枝春|万年欢|万里春|乌夜啼|临江仙引|临江仙慢|临江仙令|临江仙·夜归临皋|八六子|八声甘州|六丑|兰陵王|兰陵王慢|六州歌头|千秋岁|千秋岁引|十六字令|南歌子|南浦|南乡一剪梅|卜算子慢|卜算子令|台城路|玉楼春|玉漏迟|玉蝴蝶|玉烛新|玉京秋|古香慢|台城路|好事近|好事近慢|夺锦标|洞仙歌|凤箫吟|凤凰台上忆吹箫|风流子|风入松|风流子慢|东风第一枝|东风齐着力|东风第一枝慢|木兰花慢|木兰花令|木兰花减字|木兰花减字令|减字木兰花|菩萨蛮令|菩萨蛮慢|少年游|少年游慢|小重山|小重山令|小重山慢|小桃红|忆王孙|忆秦娥|忆旧游|忆少年|忆江南慢|忆余杭|忆故人|忆帝京|忆秦娥令|念奴娇慢|御街行|御街行慢|河传|河满子|河渎神|河渎神慢|河满子慢|河传令|河渎神令|浣溪沙慢|浣溪沙令|摊破浣溪沙|摊破南乡子|添字丑奴儿|添声杨柳枝|诉衷情|诉衷情令|诉衷情近|临江仙令|西平乐|西平乐慢|西河|西河慢|西吴曲|西江月慢|曲游春|曲玉管|探芳信|探春|探春慢|探春令|探芳新|探春芳|探春慢|望江南|望江东|望湘人|望远行|望远行慢|望江南慢|望仙门|望梅花|满庭芳|满庭芳慢|满江红慢|满路花|满路花慢|满路花令|满宫花|瑞龙吟|瑞鹤仙|瑞鹤仙影|瑞鹧鸪|瑞鹧鸪令|瑞鹤仙慢|水龙吟|水龙吟慢|水调歌头慢|水调歌头令|水调歌头曲|永遇乐慢|永遇乐令|江神子|江神子慢|江城子慢|更漏子|更漏子慢|解语花|解连环|解蹀躞|解语花慢|解连环慢|解佩令|解语花令|醉蓬莱|醉翁操|醉桃源|醉落魄|醉花间|醉花阴慢|醉垂鞭|醉公子|醉春风|醉吟商|醉红妆|醉太平|金缕曲|金缕歌|金缕衣|金明池|金盏子|金人捧露盘|钗头凤令|钗头凤慢|蝶恋花慢|蝶恋花令|眼儿媚|眼儿媚慢|眉妩|眉妩慢|眉峰碧|宝鼎现|庆春宫|庆清朝|庆清朝慢|喜迁莺|喜迁莺慢|霜叶飞|霜天晓角|雨中花|雨中花慢|雨中花令|雨霖铃慢|露华|雁儿落|隔浦莲近拍|鹧鸪天|鹧鸪天慢|鹧鸪天令|鹊踏枝|鹊桥仙慢|莺啼序|绮罗香|绮寮怨|祝英台近|青门引|青门饮|青玉案慢|青玉案令|青衫湿|青门饮慢|青门引慢|齐天乐|暗香|暗香疏影|疏影|疏影慢|暗香慢|高阳台|黄莺儿|黄莺儿慢|龙山会|贺圣朝|贺新郎慢|贺新凉|贺圣朝影|点绛唇|点绛唇慢|双双燕|双双燕慢|燕山亭|燕归梁|燕归梁慢|宴清都|宴山亭|宴桃源|宴西园|宴桃源令|渔父|渔父词|渔父家风|渔歌子令|踏莎行|踏莎行慢|踏莎行令|踏莎美人|踏鹊枝|蝶恋花令|倾杯|倾杯乐|倾杯近|倾杯令|惜分飞|惜黄花|惜黄花慢|惜秋华|惜秋华慢|惜红衣|惜春郎|惜奴娇|惜琼花|惜双双|惜双双令|惜芳菲|惜分钗|惜春令|惜余春慢|行香子慢|画堂春|画堂春慢|画堂春令|画屏春|荷叶杯|采莲子|采桑子慢|采桑子令|采莲令|采莲舞|钓船归|鹤冲天|鞓红|四字令|四园竹|四犯令|四犯剪梅花|四犯翦梅花|小楼连苑|春光好|春风袅娜|春从天上来|春草碧|春云怨|春风袅娜慢|秋蕊香|秋蕊香引|秋夜月|清平乐令|清平乐慢|清商怨|清商怨慢|清江引|清夜游|清夜游慢|淡黄柳|应天长|应天长慢|应天长令|品令|品令慢|品令令|如梦令慢|望江梅|阳关曲|阳关引|虞美人令|虞美人影|减字浣溪沙|破阵乐|戚氏|夜半乐|夜飞鹊|夜游宫|夜行船|夜行船慢|夜合花|夜合花慢|夜黄花|夜归临皋|越江吟|离亭燕|离亭宴|相思令|宫中调笑|调笑令|花非花|生查子|乌夜啼令|江楼月|双调望江南'''.split('|'))
CURVES = QU | {'四块玉', '拨不断', '寿阳曲', '折桂令', '沉醉东风', '水仙子', '卖花声', '殿前欢', '清江引', '落梅风', '双调', '正宫', '仙吕', '南吕', '商调', '越调', '中吕'}
PROSE_AUTHORS = {'司马迁', '班固', '孟子', '荀子', '老子', '墨子', '韩非', '左丘明', '刘向', '吕不韦', '刘义庆', '蒲松龄', '吴敬梓', '罗贯中', '施耐庵', '郦道元', '沈括', '张岱', '钟嵘'}
COLLECTION_AUTHORS = {'罗贯中', '施耐庵', '吴敬梓'}
TUNES.update('昭君怨|酒泉子|一落索|阮郎归|朝中措|柳梢青|浪淘沙|杏花天|感皇恩|粉蝶儿|婆罗门引|最高楼|丑奴儿近|六幺令|汉宫春|归朝欢|沁园春|哨遍|怨王孙|孤雁儿|转调满庭芳|多丽|华清引|桃源忆故人|荷华媚|天仙子|巫山一段云|菊花新|迷仙引|婆罗门令|雪梅香|迷神引|昼夜乐|竹马子|二郎神|迎新春|女冠子|古倾杯|浪淘沙慢|关河令|促拍满路花|蓦山溪|烛影摇红|琐窗寒|渡江云|花犯|青房并蒂莲|拜星月慢|尉迟杯|过秦楼|大酺|鬲溪梅令|杏花天影|凄凉犯|长亭怨慢|玲珑四犯|琵琶仙|翠楼吟|霓裳中序第一|庆宫春|八归|谒金门|山亭柳|梦江南|赤枣子|山花子|南楼令|百字令|大江东去|开元乐'.split('|'))
TUNES.discard('金缕衣')
PROSE_AUTHORS.add('庄子')
PROSE_MORE = {'祭十二郎文', '原道', '唐故监察御史赠尚书右仆射王公神道碑', '段太尉逸事状',
              '新唐书·列传第三十·褚遂良', '资治通鉴·晋纪·淝水之战', '潮州韩文公庙碑',
              '祭妹文', '策略第四', '快哉此风赋', '因擒鬼章论西羌夏人事宜札子', '游沙湖',
              '书吴道子画后', '稼说送张琥', '日喻', '乞校正陆贽奏议进御札子', '典论·论文'}


def plain(text):
    text = re.sub(r'[（(][^()（）]*(?:一作|通：|通:|版本)[^()（）]*[）)]', '', text)
    return re.sub(r'[^\u3400-\u9fff]', '', CC.convert(text))


def kind_of(title, author, body):
    base = re.split(r'[·（( /]', title)[0]
    if title.startswith('楚辞·'):
        return '诗'
    if title.startswith(('西厢记·', '杂剧·', '牡丹亭·')):
        return '曲'
    if base in CURVES and author not in {'李白', '白居易', '温庭筠', '李煜', '苏轼'}:
        return '曲'
    if base in TUNES and not (author == '李白' and base in {'长相思', '金缕衣'}) and not (author == '王维' and base == '相思'):
        return '词'
    if title in PROSE or title in PROSE_MORE or title.startswith('随园食单·') or author in PROSE_AUTHORS or (len(plain(body)) > 120 and title.endswith(('记', '说', '序', '疏', '书', '传', '铭', '论', '赋', '表', '策', '诫', '赞'))):
        return '文'
    return '诗'


def main():
    audit = json.loads((OUT/'audit.json').read_text())
    with connect(readonly=True) as db:
        existing = [dict(r) for r in db.execute("""SELECT w.id,w.display_title,v.display_text,p.display_name AS author
            FROM work w JOIN work_version v ON v.id=w.preferred_version_id JOIN work_authorship a ON a.work_id=w.id
            JOIN person p ON p.id=a.person_id""")]
    seen = defaultdict(list)
    for w in existing:
        seen[w['author']].append((plain(w['display_text']), w['id'], w['display_title']))
    selected, decisions = [], []
    for author in audit['authors']:
        if author['status'] != 'complete':
            continue
        works = json.loads((OUT/author['catalog_file']).read_text())['reference_works']
        # 先短后长，独立单篇优先；保留每一条目录的处理原因。
        for w in sorted(works, key=lambda w: len(plain(w['body']))):
            title = CC.convert(w['title']).replace(' · ', '·')
            body = CC.convert(w['body'])
            body = re.sub(r'[（(][^()（）]*(?:一作|通：|通:|版本)[^()（）]*[）)]', '', body)
            text = plain(body)
            decision = {'author': w['author'], 'title': title, 'url': w['url']}
            prior = next((old for old in seen[w['author']] if old[0] == text), None)
            contained = next((old for old in seen[w['author']] if len(text) >= 20 and text in old[0]), None)
            if prior:
                decision.update(status='matched', work_id=prior[1], reason='正文相同；标题或标点可能不同')
            elif contained:
                decision.update(status='contained_in_existing', work_id=contained[1], reason='全文已包含在现有组篇或长文内，暂不重复添加')
            elif w['author'] in COLLECTION_AUTHORS or (w['author'] == '曹雪芹' and ('回' in title or title.startswith('红楼梦'))):
                decision.update(status='book_chapter', reason='完整章回小说另按书籍目录处理；本轮不把整回作为诗词扩充')
            elif w['author'] in {'司马迁', '左丘明', '孟子', '老子'} and (len(text) > 2000 or '·' in title):
                decision.update(status='classical_book_chapter', reason='典籍分章与选篇需单独对应，避免以整卷覆盖课本选文')
            elif len(text) < 8 or len(text) > 6000 or '…' in body or '...' in body or '□' in body:
                decision.update(status='needs_text_review', reason='短残句、长篇或缺字标记，需专门核查')
            else:
                possible = [old for old in seen[w['author']] if min(len(text), len(old[0])) / max(len(text), len(old[0])) > .88]
                near = next((old for old in possible if difflib.SequenceMatcher(None, text, old[0], autojunk=False).ratio() >= .94), None)
                group_overlap = next((old for old in seen[w['author']] if len(old[0]) >= 16 and old[0] in text), None) if re.search('[二三四五六七八九十百]+首', title) else None
                if near:
                    decision.update(status='variant_candidate', work_id=near[1], reason='高度相似原文，保留异文候选，不重复入库')
                elif group_overlap:
                    decision.update(status='group_overlap', work_id=group_overlap[1], reason='组诗包含已收单首，待拆分对应')
                else:
                    key = hashlib.sha256(w['url'].encode()).hexdigest()[:20]
                    genre = kind_of(title, w['author'], body)
                    note = '依据参考目录补入公版原文，简体转换；正文结构、作者目录与重复条目已核对，尚待逐字人工终审。'
                    if w['author'] == '李白' and title in {'菩萨蛮', '忆秦娥', '清平乐'}:
                        note += '传统署名李白，作品归属存在争议。'
                    selected.append({'key': key, 'title': title, 'author': w['author'], 'dynasty': author['dynasty'],
                                     'body': [line.strip() for line in body.splitlines() if line.strip()],
                                     'source_url': w['url'], 'collective': False, 'kind_hint': genre,
                                     'form_hint': '戏曲' if title.startswith(('西厢记·', '杂剧·', '牡丹亭·')) else None,
                                     'editorial_note': note})
                    seen[w['author']].append((text, 'REF-'+key, title))
                    decision.update(status='selected', work_id='REF-'+key, kind_hint=genre)
            decisions.append(decision)
    result = {'checked_on': '2026-10-25', 'reference_author_count': 142, 'works': selected, 'decisions': decisions}
    (OUT/'curated.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    print('selected', len(selected), 'authors', len({w['author'] for w in selected}), 'characters', sum(len(''.join(w['body'])) for w in selected))
    print('genres', Counter(w['kind_hint'] for w in selected))
    print('decisions', Counter(r['status'] for r in decisions))


if __name__ == '__main__':
    main()
