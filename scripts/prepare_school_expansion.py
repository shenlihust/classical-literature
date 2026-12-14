"""采集课本候选的古代正文及目录；不复制现代译注或受保护的现代诗词全文。

运行：uv run python scripts/prepare_school_expansion.py
输出为可复核的生成数据，导入是独立的显式步骤。
"""
from __future__ import annotations

import csv
import hashlib
import html
import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/editorial/school-expansion"
REPO = "xuegushi/gushi_k12"
PUBLIC_DOMAIN_LATE_AUTHORS = {"秋瑾", "谭嗣同", "梁启超", "林觉民"}
ALIASES = {
    "庄周": "庄子", "韩非子": "韩非", "西晋·李密": "李密",
    "司马光 撰": "司马光", "刘向 撰": "刘向",
    "孟子及其弟子": "孟子", "孟子及弟子": "孟子", "陶潜": "陶渊明",
}
COLLECTIVE = {
    "佚名", "汉乐府", "北朝民歌", "《列子》", "《礼记·学记》", "《礼记》",
    "《论语》", "吕氏春秋", "山海经", "晋书", "宋代",
}
COMMON_TITLES = {
    "春江花月夜", "长恨歌", "琵琶行", "蜀道难", "将进酒", "梦游天姥吟留别",
    "月下独酌", "行路难", "侠客行", "夜宿山寺", "春夜喜雨", "闻官军收河南河北",
    "蜀相", "客至", "兵车行", "石壕吏", "茅屋为秋风所破歌", "登岳阳楼",
    "山居秋暝", "相思", "鹿柴", "鸟鸣涧", "竹里馆", "送元二使安西", "终南别业",
    "赋得古原草送别", "忆江南", "问刘十九", "观刈麦", "卖炭翁", "钱塘湖春行",
    "饮酒", "归园田居", "归去来兮辞", "桃花源记", "短歌行", "龟虽寿",
    "观沧海", "白马篇", "洛神赋", "兰亭集序", "陈情表", "出师表", "诫子书",
    "念奴娇·赤壁怀古", "定风波·莫听穿林打叶声", "江城子·乙卯正月二十日夜记梦",
    "江城子·密州出猎", "卜算子·黄州定慧院寓居作", "水调歌头·明月几时有",
    "声声慢·寻寻觅觅", "一剪梅·红藕香残玉簟秋", "如梦令·常记溪亭日暮",
    "如梦令·昨夜雨疏风骤", "醉花阴·薄雾浓云愁永昼", "武陵春·春晚",
    "青玉案·元夕", "永遇乐·京口北固亭怀古", "破阵子·为陈同甫赋壮词以寄之",
    "西江月·夜行黄沙道中", "丑奴儿·书博山道中壁", "摸鱼儿·更能消几番风雨",
    "满江红·写怀", "雨霖铃·寒蝉凄切", "蝶恋花·伫倚危楼风细细",
    "鹊桥仙·纤云弄巧", "虞美人·春花秋月何时了", "相见欢·无言独上西楼",
    "浪淘沙令·帘外雨潺潺", "扬州慢·淮左名都", "卜算子·咏梅",
    "钗头凤·红酥手", "游山西村", "示儿", "书愤", "十一月四日风雨大作",
    "过零丁洋", "正气歌", "天净沙·秋思", "山坡羊·潼关怀古", "墨梅", "石灰吟",
    "竹石", "长相思·山一程", "木兰花·拟古决绝词柬友", "临江仙·滚滚长江东逝水",
}
COMMON_AUTHORS = {
    "李白", "杜甫", "王维", "白居易", "陶渊明", "曹操", "曹植", "王羲之", "李密",
    "诸葛亮", "苏轼", "李清照", "辛弃疾", "岳飞", "柳永", "秦观", "李煜", "姜夔",
    "陆游", "文天祥", "马致远", "张养浩", "王冕", "于谦", "郑燮", "纳兰性德",
    "杨慎", "张若虚",
}


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "ClassicalLiteratureEditorial/1.0"})
    with urllib.request.urlopen(request, timeout=45) as response:
        return response.read()


def clean(value):
    value = html.unescape(str(value)).replace("\u3000", " ").replace("\xa0", " ")
    return re.sub(r"<[^>]+>", "", value).strip()


def plain(value):
    return re.sub(r"[^\u3400-\u9fff]", "", value)


def main():
    revision = json.loads(fetch(f"https://api.github.com/repos/{REPO}/commits/main"))["sha"]
    records, excluded, author_facts, sources = [], [], {}, []
    curriculum = []
    for path in OUT.glob("curriculum-*-2025.tsv"):
        with path.open() as stream:
            curriculum.extend(csv.DictReader(stream, delimiter="\t"))
    for filename in ("poems.json", "poems_highschool.json"):
        url = f"https://raw.githubusercontent.com/{REPO}/{revision}/src/data/{filename}"
        blob = fetch(url)
        source = {"url": url, "revision": revision, "sha256": hashlib.sha256(blob).hexdigest(),
                  "checked_on": "2026-10-25", "file": filename}
        sources.append(source)
        values = json.loads(blob)
        for index, item in enumerate(values):
            title, raw_author = clean(item["title"]), clean(item["author"])
            grade = item.get("grade", 0)
            author = ALIASES.get(raw_author, raw_author)
            content = item["content"]
            body = [clean(line) for line in (content if isinstance(content, list) else content.splitlines())]
            body = [line for line in body if line]
            normalized_body = plain("".join(body))
            in_curriculum = any(
                (author == entry["author"] or author in COLLECTIVE) and
                any(opening in normalized_body for opening in entry["incipit"].split("|"))
                for entry in curriculum
            )
            common = raw_author in COMMON_AUTHORS and any(title == name or title.startswith(name + "·") or title.startswith(name + "（")
                         or title.startswith(name + "(") for name in COMMON_TITLES)
            if filename == "poems.json" and not (isinstance(grade, int) and grade > 0 or common or in_curriculum):
                continue
            dynasty = item["dynasty"]
            if dynasty in {"现代", "近现代", "近代", "当代"} and author not in PUBLIC_DOMAIN_LATE_AUTHORS:
                excluded.append({"title": title, "author": author, "reason": "modern_text_not_copied",
                                 "source_url": url, "source_index": index})
                continue
            assert body and all("<" not in line for line in body), title
            key = hashlib.sha256((author + "\n" + plain("".join(body))).encode()).hexdigest()[:20]
            record = {"key": key, "title": title, "author": author, "source_attribution": raw_author,
                      "collective": author in COLLECTIVE, "dynasty": dynasty,
                      "kind_hint": item.get("type"), "body": body,
                      "source_url": url, "source_file": filename, "source_index": index,
                      "curriculum_hint": {"grade": grade, "term": item.get("term"),
                                          "label": item.get("collection_label"),
                                          "verification": "third_party_candidate_not_textbook_certified"},
                      "selection": "school_candidate" if grade or in_curriculum or filename == "poems_highschool.json" else "common_classic"}
            records.append(record)
            info = item.get("author_info") or {}
            if author not in COLLECTIVE and info.get("description"):
                author_facts.setdefault(author, {"name": author, "dynasty": dynasty,
                                               "reference_description": clean(info["description"]),
                                               "source_url": url, "source_index": index})
    OUT.mkdir(parents=True, exist_ok=True)
    # Raw modern commentary is never stored; author descriptions are private research input only.
    (OUT / "candidates.json").write_text(json.dumps({"sources": sources, "works": records,
                                                   "excluded": excluded}, ensure_ascii=False, indent=2) + "\n")
    private = ROOT / "var/editorial"
    private.mkdir(parents=True, exist_ok=True)
    (private / "school-author-facts.private.json").write_text(json.dumps(author_facts, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"revision": revision, "source_records": len(records),
                      "unique_text_fingerprints": len({r['key'] for r in records}),
                      "author_fact_records": len(author_facts), "excluded": excluded}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
