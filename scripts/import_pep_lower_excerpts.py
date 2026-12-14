"""Add textbook excerpts whose source works are not in the reading library."""

import hashlib

from apply_pep_path_variants import insert
from pypinyin import Style, lazy_pinyin

from classical_literature.db import connect

EXCERPTS = (
    ("rulin-huhu", "儒林外史·屠户见女婿", "屠户见女婿衣裳后襟滚皱了许多，一路低着头替他扯了几十回。", "pep-junior-9b-2018", "名著导读·儒林外史", "66", "教材引《儒林外史》"),
    ("sichuan-fengjing", "四川俗语·峨眉天下秀", "峨眉天下秀，夔门天下险，剑阁天下雄，青城天下幽。", "pep-junior-9b-2018", "第四单元·第14课·山水画的意境", "79", "教材称四川人说，未注明出处"),
    ("sanguozhi-qinchengmashehu", "吴主传·亲乘马射虎", "亲乘马射虎。", "pep-junior-9b-2018", "第三单元·第12课·江城子·注释", "58", "《三国志·吴书·吴主传》"),
    ("jinshu-zhulue", "晋书·天狼主侵掠", "主侵掠。", "pep-junior-9b-2018", "第三单元·第12课·江城子·注释", "58", "《晋书·天文志》"),
    ("shiyu-yiyongsanzhang", "世语·一踊三丈", "一踊三丈。", "pep-junior-9b-2018", "第三单元·第12课·破阵子·注释", "59", "《三国志·蜀书·先主传》注引《世语》"),
    ("yanyu-jingang", "谚语·金刚怒目", "金刚怒目，不如菩萨低眉。", "pep-junior-9b-2018", "第四单元·第15课·无言之美", "84", "教材称中国谚语，未注明出处"),
    ("geyan-dushuxuyongyi", "格言·读书须用意", "读书须用意，一字值千金。", "pep-primary-6b-2019", "第二单元·日积月累", "40", "教材未注明出处"),
    ("geyan-modaojunxingzao", "格言·莫道君行早", "莫道君行早，更有早行人。", "pep-primary-6b-2019", "第二单元·日积月累", "40", "教材未注明出处"),
    ("geyan-tingjunyixihua", "格言·听君一席话", "听君一席话，胜读十年书。", "pep-primary-6b-2019", "第二单元·日积月累", "40", "教材未注明出处"),
    ("geyan-luyaozhimali", "格言·路遥知马力", "路遥知马力，日久见人心。", "pep-primary-6b-2019", "第二单元·日积月累", "40", "教材未注明出处"),
    ("geyan-jinshuizhiyuxing", "格言·近水知鱼性", "近水知鱼性，近山识鸟音。", "pep-primary-6b-2019", "第二单元·日积月累", "40", "教材未注明出处"),
    ("linzexu-gouli", "林则徐诗句·苟利国家生死以", "苟利国家生死以，岂因祸福避趋之。", "pep-primary-5b-2019", "第四单元·单元首页", "53", "教材署清代林则徐"),
    ("geyan-zaihua", "格言·有意栽花花不发", "有意栽花花不发，无心插柳柳成荫。", "pep-primary-6b-2019", "第四单元·日积月累", "78", "教材未注明出处"),
    ("geyan-liangyao", "格言·良药苦口利于病", "良药苦口利于病，忠言逆耳利于行。", "pep-primary-6b-2019", "第四单元·日积月累", "78", "教材未注明出处"),
    ("geyan-shuyujing", "格言·树欲静而风不止", "树欲静而风不止，子欲养而亲不待。", "pep-primary-6b-2019", "第四单元·日积月累", "78", "教材未注明出处"),
    ("geyan-changjiang", "格言·常将有日思无日", "常将有日思无日，莫把无时当有时。", "pep-primary-6b-2019", "第四单元·日积月累", "78", "教材未注明出处"),
    ("geyan-shudaoyong", "格言·书到用时方恨少", "书到用时方恨少，事非经过不知难。", "pep-primary-6b-2019", "第四单元·日积月累", "78", "教材未注明出处"),
    ("zhouyi-tianxing", "周易·天行健", "天行健，君子以自强不息。", "pep-primary-4b-2019", "第七单元·日积月累", "120", "《周易》"),
    ("lunyu-buyuan", "论语·不怨天", "不怨天，不尤人。", "pep-primary-4b-2019", "第七单元·日积月累", "120", "《论语》"),
    ("lunyu-tandang", "论语·君子坦荡荡", "君子坦荡荡，小人长戚戚。", "pep-primary-5b-2019", "第八单元·日积月累", "118", "《论语》"),
    ("zhuzi-youzhi", "朱子语类·人有耻", "人有耻，则能有所不为。", "pep-primary-5b-2019", "第八单元·日积月累", "118", "《朱子语类》"),
    ("zhouyi-qiongze", "周易·穷则变", "穷则变，变则通，通则久。", "pep-primary-6b-2019", "第五单元·日积月累", "96", "《周易》"),
    ("liji-gourixin", "礼记·苟日新", "苟日新，日日新，又日新。", "pep-primary-6b-2019", "第五单元·日积月累", "96", "《礼记》"),
    ("huainanzi-goulimin", "淮南子·苟利于民", "苟利于民，不必法古；苟周于事，不必循旧。", "pep-primary-6b-2019", "第五单元·日积月累", "96", "《淮南子》"),
    ("qianqi-xiangling", "省试湘灵鼓瑟·曲终人不见", "曲终人不见，江上数峰青。", "pep-junior-9b-2018", "第四单元·第15课·无言之美", "83", "钱起《省试湘灵鼓瑟》"),
    ("lunyu-yanghuo-wuyan", "论语·阳货·予欲无言", "予欲无言。子如不言，则小子何述焉？天何言哉？四时行焉，百物生焉。天何言哉？", "pep-junior-9b-2018", "第四单元·第15课·无言之美", "81", "《论语·阳货》"),
    ("yingxiongji-dalue", "英雄记钞·亮独观其大略", "三人务于精熟，而亮独观其大略。", "pep-junior-9b-2018", "第四单元·第13课·不求甚解", "74", "《英雄记钞》"),
    ("luxiangshan-dushu", "陆象山语录·读书且平平读", "读书且平平读，未晓处且放过，不必太滞。", "pep-junior-9b-2018", "第四单元·第13课·不求甚解", "75", "陆象山的语录"),
    ("helinyulu-huama", "鹤林玉露·画马", "大概画马者，必先有全马在胸中。", "pep-junior-9b-2018", "第四单元·第14课·山水画的意境·注释", "78", "罗大经《鹤林玉露》"),
    ("baijuyi-huangji", "白居易诗句·黄鸡催晓", "黄鸡催晓丑时鸣。", "pep-primary-6b-2019", "古诗词诵读·浣溪沙·注释", "119", "白居易诗句"),
    ("simaguang-peiju", "司马光论裴矩", "裴矩佞于隋而诤于唐，非其性之有变也。君恶闻其过，则诤化为佞；君乐闻其过，则佞化为诤。", "pep-junior-9b-2018", "第二单元·第6课·变色龙·拓展材料", "27", "司马光评论"),
    ("wenxin-wuse-qing", "文心雕龙·物色·情以物迁", "情以物迁，辞以情发。", "pep-primary-6b-2019", "第三单元·交流平台", "50", "《文心雕龙·物色》（教材未注明出处）"),
    ("lunyu-junziguqiong", "论语·卫灵公·君子固穷", "君子固穷。", "pep-junior-9b-2018", "第二单元·第5课·孔乙己·注释", "19", "《论语·卫灵公》"),
    ("xiyouji-xianshi", "西游记·仙石", "每受天真地秀，日精月华，感之既久，遂有灵通之意。", "pep-primary-5b-2019", "第二单元·语文园地·交流平台", "37", "《猴王出世》"),
    ("pipa-pipa", "谐音故事·枇杷和琵琶", "枇杷不是此琵琶，只恨当年识字差。若使琵琶能结果，满城箫管尽开花。", "pep-primary-5b-2019", "第三单元·综合性学习·阅读材料", "45", "教材古代谐音故事，未署作者"),
    ("fengshen-youzhi", "封神演义·有志不在年高", "有志不在年高。", "pep-primary-4b-2019", "第六单元·第19课·小英雄雨来", "84", "《封神演义》亦见此句；教材未注明出处"),
    ("xiyouji-jinjia", "西游记·孙悟空形象", "身穿金甲亮堂堂，头戴金冠光映映。手举金箍棒一根，足踏云鞋皆相称。一双怪眼似明星，两耳过肩查又硬。", "pep-primary-5b-2019", "第二单元·语文园地·词句段运用", "38", "《西游记》人物描写；教材未注明出处"),
    ("shuihu-wusong", "水浒传·武松形象", "身躯凛凛，相貌堂堂。一双眼光射寒星，两弯眉浑如刷漆。胸脯横阔，有万夫难敌之威风；语话轩昂，吐千丈凌云之志气。", "pep-primary-5b-2019", "第二单元·语文园地·词句段运用", "38", "《水浒传》人物描写；教材未注明出处"),
    ("jingyanggang-bangwen", "景阳冈·过冈榜文", "但有过往客商，可于巳、午、未三个时辰，结伙成队过冈。请勿自误。", "pep-primary-5b-2019", "第二单元·语文园地·词句段运用", "38", "本单元《景阳冈》课文引句"),
    ("xiyouji-shihou", "西游记·石猴出水", "石猴喜不自胜，急抽身往外便走，复瞑目蹲身，跳出水外。", "pep-primary-5b-2019", "第二单元·语文园地·词句段运用", "38", "本单元《猴王出世》课文引句"),
    ("xiyouji-qiansui", "西游记·猴王称王", "众猴听说，即拱伏无违。一个个序齿排班，朝上礼拜，都称“千岁大王”。", "pep-primary-5b-2019", "第二单元·语文园地·词句段运用", "38", "本单元《猴王出世》课文引句"),
    ("xiyouji-doufa", "西游记·孙行者与牛魔王斗法", "这大圣收了金箍棒，捻诀念咒，摇身一变，变作一个海东青，飕的一翅，钻在云眼里，倒飞下来，落在天鹅身上，抱住颈项嗛眼。那牛王也知是孙行者变化，急忙抖抖翅，变作一只黄鹰，返来嗛海东青。行者又变作一个乌凤，专一赶黄鹰。牛王识得，又变作一只白鹤，长唳一声，向南飞去。行者立定，抖抖翎毛，又变作一只丹凤，高鸣一声。那白鹤见凤是鸟王，诸禽不敢妄动，刷的一翅，淬下山崖，将身一变，变作一只香獐，乜乜些些，在崖前吃草。行者认得，也就落下翅来，变作一只饿虎，剪尾跑蹄，要来赶獐作食。魔王慌了手脚，又变作一只金钱花斑的大豹，要伤饿虎。行者见了，迎着风，把头一幌，又变作一只金眼狻猊，声如霹雳，铁额铜头，复转身要食大豹。牛王着了急，又变作一个人熊，放开脚，就来擒那狻猊。行者打个滚，就变作一只赖象，鼻似长蛇，牙如竹笋，撒开鼻子，要去卷那人熊。", "pep-primary-5b-2019", "第二单元·快乐读书吧", "39", "吴承恩《西游记》第六十一回"),
    ("huju-ren-heng", "胡居仁对联·苟有恒", "苟有恒，何必三更眠五更起；最无益，莫过一日曝十日寒。", "pep-junior-9b-2018", "第一单元·写作实践", "16", "明代学者胡居仁撰写的对联"),
    ("lunyu-duohuzai", "论语·子罕·多乎哉", "多乎哉？不多也。", "pep-junior-9b-2018", "第二单元·第5课·孔乙己·注释", "20", "《论语·子罕》"),
    ("rulin-woxian", "卧闲草堂评儒林外史", "读竟乃觉日用酬酢之间，无往而非《儒林外史》。", "pep-junior-9b-2018", "名著导读·儒林外史", "66", "卧闲草堂本《儒林外史》评语"),
    ("rulin-qingxian", "清闲斋老人评儒林外史", "其人性情心术，一一活现纸上。", "pep-junior-9b-2018", "名著导读·儒林外史·专题探究", "66", "清闲斋老人评语"),
    ("dufu-yuezhonggui", "一百五日夜对月·斫却月中桂", "斫却月中桂，清光应更多。", "pep-junior-9b-2018", "课外古诗词诵读·太常引·注释", "70", "杜甫《一百五日夜对月》"),
    ("jinghao-huasong", "荆浩画松·凡数万本", "凡数万本，始得其真。", "pep-junior-9b-2018", "第四单元·第14课·山水画的意境", "78", "教材叙述荆浩画松；《笔法记》通行本作‘凡数万本，方如其真’"),
    ("hongloumeng-piyue", "红楼梦·披阅十载", "披阅十载，增删五次。", "pep-junior-9b-2018", "第四单元·写作·修改润色", "90", "教材将此句用于描述曹雪芹创作《红楼梦》"),
    ("shiji-taishigong-chen", "太史公自序·陈涉发迹", "桀、纣失其道而汤、武作，周失其道而《春秋》作，秦失其政而陈涉发迹。", "pep-junior-9b-2018", "第六单元·第22课·陈涉世家·思考探究", "132", "司马迁《太史公自序》"),
    ("sanguozhi-tuogu", "先主传·托孤", "汝与丞相从事，事之如父。", "pep-junior-9b-2018", "第六单元·第23课·出师表·注释", "135", "教材注释中刘备对刘禅所言"),
    ("sanguozhi-yizhao", "先主传·先主遗诏", "勿以恶小而为之，勿以善小而不为。惟贤惟德，能服于人。", "pep-junior-9b-2018", "第六单元·第23课·出师表·注释", "135", "《三国志·蜀书·先主传》裴松之注所引刘备遗诏"),
    ("liji-quli-mao", "礼记·曲礼上·八十九十曰耄", "八十九十曰耄。", "pep-junior-9b-2018", "第三单元·第11课·送东阳马生序·注释", "55", "《礼记·曲礼上》"),
)

# Only attribute where the textbook explicitly names the author and the person
# is already present in the library. Other excerpts retain their source note.
AUTHOR_IDS = {
    "qianqi-xiangling": "priority-person:d5d34bba55b1350fcaea011c",
    "baijuyi-huangji": "school-author:811b36178376f6dd06f77a6c",
    "dufu-yuezhonggui": "P07",
    "shiji-taishigong-chen": "school-author:301f64c0bc1f18dce0ca5221",
    "simaguang-peiju": "school-author:c5a1ff9cb9e1b1ed63b36c0d",
}


def main():
    raise SystemExit("教材引句不再单独收录；独立课文节选通过教材篇目导入。")
    with connect() as db:
        assert tuple(db.execute("SELECT current_database(),current_schema()").fetchone()) == ("classical_literature", "public")
        db.begin_import()
        for slug, title, body, volume_id, section, page, source_title in EXCERPTS:
            wid, source = f"pep-excerpt:{slug}", "pep:" + volume_id.removeprefix("pep-")
            vid, citation = f"{wid}:v1", f"{source}:excerpt:{slug}"
            if db.execute("SELECT 1 FROM work WHERE id=?", (wid,)).fetchone():
                continue
            insert(db, "citation", dict(id=citation, source_document_id=source, locator=f"第{page}页，{section}，{title}", retrieved_at="2026-10-29"))
            kind = "poem" if slug in {"qianqi-xiangling", "baijuyi-huangji", "pipa-pipa", "dufu-yuezhonggui", "linzexu-gouli"} else "prose"
            insert(db, "work", dict(id=wid, display_title=title, kind=kind, preferred_version_id=None, status="published", revision=1))
            insert(db, "work_version", dict(id=vid, work_id=wid, version_label="教材摘句", source_document_id=source, display_text=body,
                   script="Hans", transform_note=f"来源说明：{source_title}；仅收教材所引摘句，待人工终审。", revision=1,
                   status="published", review_status="ai_reviewed"))
            insert(db, "work_version_source", dict(work_version_id=vid, source_document_id=source, role="primary", citation_id=citation, editorial_note="仅收教材摘句"))
            insert(db, "segment", dict(id=wid+":title", work_version_id=vid, parent_segment_id=None, kind="title", ordinal=0, text=title))
            insert(db, "segment", dict(id=wid+":p1", work_version_id=vid, parent_segment_id=None, kind="paragraph", ordinal=1, text=body))
            sid = wid + ":p1:s1"
            insert(db, "segment", dict(id=sid, work_version_id=vid, parent_segment_id=wid+":p1", kind="sentence", ordinal=0, text=body))
            readings = lazy_pinyin(body, style=Style.TONE, errors=lambda s: list(s))
            assert len(readings) == len(body)
            for offset, char in enumerate(body):
                if "\u3400" <= char <= "\u9fff":
                    insert(db, "pronunciation", dict(id=f"{sid}:p{offset}", segment_id=sid, start_offset=offset, end_offset=offset+1,
                           character=char, reading=readings[offset], scheme="pinyin_tone_mark", method="dictionary_context_draft",
                           note="教材摘句自动注音，待人工校核。", status="published"))
            db.execute("UPDATE work SET preferred_version_id=? WHERE id=?", (vid, wid))
            key = "|".join((volume_id, wid, title, section, page))
            ident = "tw-" + hashlib.sha256(key.encode()).hexdigest()[:24]
            insert(db, "textbook_work", dict(id=ident, textbook_volume_id=volume_id, work_id=wid, work_version_id=vid,
                   textbook_title=title, section_name=section, printed_page=page, selection_note=f"来源说明：{source_title}；此条仅收教材摘句。",
                   start_offset=0, end_offset=len(body), review_status="published", checked_on="2026-10-29"))
            print(title, len(body))
        for slug, person_id in AUTHOR_IDS.items():
            wid = f"pep-excerpt:{slug}"
            assert db.execute("SELECT status FROM person WHERE id=?", (person_id,)).fetchone()[0] == "published"
            citation = db.execute("SELECT citation_id FROM work_version_source WHERE work_version_id=? AND role='primary'", (wid + ":v1",)).fetchone()[0]
            db.execute("""INSERT INTO work_authorship (work_id,person_id,role,certainty,citation_id,display_order)
                          VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING""", (wid, person_id, "author", "confirmed", citation, 0))
        db.check_constraints()
        db.commit()


if __name__ == "__main__":
    main()
