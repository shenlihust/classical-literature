"""显式校正第三方候选的混乱体裁；只更新本批草稿作品元数据。"""
from .db import connect
from .importer import insert, stable_id

PROSE = set('''三峡|三顾茅庐|与元九书（选段）|与妻书|与朱元思书|两小儿辩日|中庸（选段）|书戴高画牛|人间词话（选段）|伯牙鼓琴|促织|典论·论文（选段）|兼爱|刘姥姥进大观园|前出师表|劝学|北冥有鱼|卖油翁|司马光|周亚夫军细柳|咏雪 / 咏雪联句|唐雎不辱使命|囊萤夜读|大道之行也|孙权劝学|孟子（浩然之气选段）|季氏将伐颛臾|学弈|守株待兔|富贵不能淫|小石潭记|少年中国说(节选)|屈原列传|庄子与惠子游于濠梁|得道多助，失道寡助|愚公移山|报任安书|智取生辰纲|曹刿论战|杂说四·马说|杞人忧天|杨氏之子|核舟记|毛诗序（选段）|活板|湖心亭看雪|滕王阁序|爱莲说|狼三则·其二|王戎不取道旁李|生于忧患，死于安乐|登泰山记|石钟山记|种树郭橐驼传|穿井得一人|答谢中书书|精卫填海|老子八章|自相矛盾|范进中举|虽有嘉肴|论语十二章（初中选章）|论语十二章（高中选章）|论语读书三则|诗品序（选段）|诫子书|读书有三到|读书须有志有识有恒|谏太宗十思疏|谏逐客书|过秦论·上篇|送东阳马生序|送东阳马生序(节选)|邹忌讽齐王纳谏|铁杵成针|阿房宫赋|陈太丘与友期 / 期行|陈情表|陈涉世家|陋室铭|项脊轩志|题画（选段）|鱼我所欲也|鸿门宴|黄冈竹楼记|齐桓晋文之事|五代史伶官传序|五石之瓠|人皆有不忍人之心|兰亭集序|大学之道|子路、曾皙、冉有、公西华侍坐|庖丁解牛|归去来兮辞·并序|烛之武退秦师|答司马谏议书|老子四章|苏武传(节选)'''.split('|'))
CI = set('''一剪梅|丑奴儿|临江仙|南乡子|卜算子|声声慢|太常引|如梦令|定风波|忆江南|念奴娇|扬州慢|木兰花|桂枝香|水调歌头|永遇乐|江城子|浣溪沙|清平乐|渔家傲|渔歌子|满江红|破阵子|虞美人|西江月|贺新郎|采桑子|长相思|鹊桥仙|摸鱼儿|望海潮|武陵春|浪淘沙令|相见欢|苏幕遮|菩萨蛮|蝶恋花|行香子|醉花阴|钗头凤|雨霖铃|青玉案'''.split('|'))
QU = {'天净沙', '山坡羊', '朝天子', '惊梦', '杂剧', '长亭送别（端正好）'}


def classify(title):
    if title in PROSE:
        return 'prose', None
    if title.split('·')[0] in CI or title == '渔父歌':
        return 'ci', '词'
    if title.split('·')[0] in QU:
        return 'poem', '戏曲' if title.startswith(('惊梦', '杂剧', '长亭')) else '散曲'
    return 'poem', None


def correct_genres(path=None):
    changed = []
    with connect(path) as db:
        db.begin_import()
        rows = list(db.execute("""SELECT w.id,w.display_title,w.kind,w.revision,w.status FROM work w
            WHERE EXISTS (SELECT 1 FROM work_source_mapping m JOIN source_record r ON r.id=m.source_record_id
                          WHERE m.work_id=w.id AND r.source_id='curated:school-classics:2026-10-25')
            ORDER BY w.id"""))
        for row in rows:
            kind, form = classify(row['display_title'])
            if row['status'] != 'draft':
                if row['kind'] != kind:
                    raise ValueError('Cannot revise non-draft genre: '+row['id'])
                continue
            if row['kind'] != kind:
                db.execute('UPDATE work SET kind=?,revision=revision+1,updated_at=CURRENT_TIMESTAMP WHERE id=?', (kind, row['id']))
                insert(db, 'revision_log', id=stable_id('school-genre-review', row['id']),
                       entity_table='work', entity_id=row['id'], revision=row['revision']+1,
                       action='metadata_correction', actor='editorial_importer',
                       reason=f"课本体裁校核：{row['kind']} → {kind}；正文与版本未修改。")
                changed.append(row['display_title'])
            if form:
                tid = stable_id('form', form)
                db.execute('INSERT INTO taxonomy_term(id,dimension,name,aliases,applicable_kinds,definition) VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING',
                           (tid, 'form', form, '', kind, '传统体裁；戏曲/散曲暂归诗与词浏览大类。'))
                db.execute('INSERT INTO work_term(work_id,term_id,origin,review_status) VALUES (?,?,?,?) ON CONFLICT DO NOTHING',
                           (row['id'], tid, 'editorial', 'ai_reviewed'))
        db.check_constraints()
        db.commit()
    return {'changed_genres': len(changed), 'titles': changed}


if __name__ == '__main__':
    import json
    print(json.dumps(correct_genres(), ensure_ascii=False))
