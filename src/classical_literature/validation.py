"""导入前校验：不使用可被python -O关闭的assert，不执行包内Python文件。"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

WORK_IDS = tuple(f"W{i:02}" for i in range(1, 21))
PACKAGE_FILES = ("sources.json", "people.json", "source-texts.private.json") + tuple(
    f"{wid}.json" for wid in WORK_IDS
)


class PackageError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise PackageError(message)


def is_han(char):
    return unicodedata.name(char, "").startswith("CJK UNIFIED IDEOGRAPH")


def unique(rows, key="id"):
    ids = [r[key] for r in rows]
    require(len(ids) == len(set(ids)), f"{key}出现重复值")
    return {r[key]: r for r in rows}


def read_package(directory: Path) -> dict[str, bytes]:
    # 白名单，不导入boundary-cases、media-cases、editorial或任意新增文件。
    unexpected = {p.stem for p in directory.glob("W*.json")} - set(WORK_IDS)
    require(not unexpected, f"首批包存在未登记作品：{sorted(unexpected)}")
    return {name: (directory / name).read_bytes() for name in PACKAGE_FILES}


def validate_package(raw: dict[str, bytes]) -> dict:
    require(set(raw) == set(PACKAGE_FILES), "内容包文件不完整")
    data = {name: json.loads(value.decode("utf-8")) for name, value in raw.items()}
    sources = unique(data["sources.json"]["sources"])
    people = data["people.json"]
    persons = unique(people["persons"])
    works = [data[f"{wid}.json"] for wid in WORK_IDS]
    require(len(persons) == 11, "本批应有11位人物")
    require(sum(bool(p["author_profile"]) for p in persons.values()) == 10, "本批应有10位作者")
    for source in sources.values():
        require(source["locator"] and source["title"], "来源缺少标题或定位")
        require(source["url"].startswith("https://"), "来源URL必须是HTTPS")
    all_segments = set()
    for w, wid in zip(works, WORK_IDS):
        require(w["id"] == wid, f"{wid}文件名和内部ID不一致")
        require(w["script"] == "Hans" and w["status"] == "draft", f"{wid}必须是简体草稿")
        require(w["author_ids"] and set(w["author_ids"]) <= persons.keys(), f"{wid}作者引用无效")
        require(w["version"]["primary_source_id"] in sources, f"{wid}底本引用无效")
        require(set(w["version"]["supporting_source_ids"]) <= sources.keys(), "交叉来源引用无效")
        review = w["proofreading"]
        require(review["status"] == "completed" and review["reviewer_kind"] == "ai"
                and review["publication_status"] == "unpublished", f"{wid}校读身份或状态异常")
        require(set(review["source_ids"]) <= sources.keys(), "校读来源引用无效")
        ss = unique(w["segments"])
        require(not all_segments.intersection(ss), "跨作品片段ID重复")
        all_segments.update(ss)
        parents = [s for s in ss.values() if s["parent_id"] is None and s["kind"] != "title"]
        titles = [s for s in ss.values() if s["kind"] == "title"]
        require(len(titles) == 1 and titles[0]["text"] == w["title"], f"{wid}标题片段异常")
        require("\n".join(s["text"] for s in parents) == w["version"]["display_text"],
                f"{wid}正文段落重组不一致")
        for p in parents:
            children = [s for s in ss.values() if s["parent_id"] == p["id"]]
            require(children and "".join(s["text"] for s in children) == p["text"],
                    f"{wid}句段重组不一致")
        for s in ss.values():
            require(s["version_id"] == w["version"]["id"], "片段版本错配")
            if s["parent_id"]:
                require(s["parent_id"] in ss and ss[s["parent_id"]]["parent_id"] is None,
                        "片段父级无效")
        pronunciation = unique(w["pronunciations"], "segment_id")
        expected = {s["id"] for s in ss.values() if s["kind"] in ("sentence", "title")}
        require(set(pronunciation) == expected, f"{wid}拼音覆盖不完整")
        for sid, p in pronunciation.items():
            text = ss[sid]["text"]
            positions = [(i, c) for i, c in enumerate(text) if is_han(c)]
            require([(t["start"], t["char"]) for t in p["tokens"]] == positions,
                    f"{wid}逐字拼音码点错配")
            for t in p["tokens"]:
                require(t["end"] == t["start"] + 1 and t["reading"]
                        and re.fullmatch(r"[a-züāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜńňǹḿê]+", t["reading"]),
                        f"{wid}拼音字段无效")
        unique(w["teaching"])
        translated = set()
        kinds = set()
        for t in w["teaching"]:
            require(t["status"] == "draft" and t["content"] and t["anchors"], "教学内容缺失")
            require(set(t.get("source_ids", [])) <= sources.keys(), "教学参考来源无效")
            if t["kind"] in {"background", "appreciation"}:
                require(t.get("source_ids"), "背景和赏析须保留参考来源")
            kinds.add(t["kind"])
            for a in t["anchors"]:
                require(a["segment_id"] in ss, "教学锚点不存在")
                text = ss[a["segment_id"]]["text"]
                require(0 <= a["start"] < a["end"] <= len(text), "教学锚点越界")
                if t["kind"] == "annotation":
                    require(text[a["start"]:a["end"]] == t["term"], "注释锚点词语不一致")
                elif t["kind"] == "translation":
                    require(a["start"] == 0 and a["end"] == len(text), "本批译文须覆盖完整句")
                    translated.add(a["segment_id"])
        require(translated == {s["id"] for s in ss.values() if s["kind"] == "sentence"},
                f"{wid}全文译文覆盖不完整")
        require({"translation", "annotation", "guide"} <= kinds, "教学内容类型不完整")

    def valid_date(date):
        if date:
            require(date["source_id"] in sources and date["year_min"] <= date["year_max"],
                    "历史日期来源或范围无效")
            require(date.get("month") is None and date.get("day") is None, "本批不采用精确月日")
            require(date["calendar"] == "common_era_year", "本批日期需明确公元年")
    for p in persons.values():
        require(set(p["source_ids"]) <= sources.keys(), "人物来源引用无效")
        valid_date(p["birth"])
        valid_date(p["death"])
        if p["birth"] and p["death"]:
            require(p["birth"]["year_max"] <= p["death"]["year_min"], "生卒先后无效")
        if p["author_profile"]:
            require(p["name_pinyin"] and p["dynasty"], "作者基本资料缺失")
            expected = {w["id"] for w in works if p["id"] in w["author_ids"]}
            require(set(p["author_profile"]["representative_work_ids"]) == expected,
                    "作者代表作与署名不一致")
        for e in p.get("fact_evidence", []):
            require(e["source_id"] in sources and e["alternative_source_id"] in sources,
                    "人物异说来源无效")
    relation_keys = set()
    for r in unique(people["relations"]).values():
        require(r["from_person_id"] in persons and r["to_person_id"] in persons, "关系人物不存在")
        require(r["from_person_id"] != r["to_person_id"], "人物关系不可自连")
        require(r["directed"] or r["from_person_id"] < r["to_person_id"], "对称关系应规范排序")
        key = (r["from_person_id"], r["to_person_id"], r["type"])
        require(key not in relation_keys, "本批关系重复")
        relation_keys.add(key)
        require(r["evidence"] and all(e["source_id"] in sources and e["locator"]
                                    for e in r["evidence"]), "关系缺少可定位证据")
    places = unique(people.get("places", []))
    for p in places.values():
        require(p["historical_name"] and p["certainty"] == "text_attested", "地点需有文献依据")
        require(not ({"latitude", "longitude"} & p.keys()), "本批地点不采用未经核验的坐标")
    for e in unique(people["events"]).values():
        valid_date(e["date"])
        require(e["date"] and e["title"] and e["status"] == "draft", "事件须有年份、标题且为草稿")
        require(set(e.get("place_ids", [])) <= places.keys(), "事件地点引用无效")
        require(set(e.get("work_ids", [])) <= set(WORK_IDS), "事件作品引用无效")
        for wid in e.get("work_ids", []):
            require(set(data[f"{wid}.json"]["author_ids"]) & set(e["person_ids"]), "事件作品作者不匹配")
        require(all(ev["source_id"] in sources and ev.get("locator")
                    for ev in e.get("evidence", [])), "事件证据定位无效")
        require(e["person_ids"] and set(e["person_ids"]) <= persons.keys(), "事件人物引用无效")
        require(e["source_ids"] and set(e["source_ids"]) <= sources.keys(), "事件来源引用无效")
    for w in works:
        valid_date(w["composition_date"])
    raw_texts = data["source-texts.private.json"]
    require(raw_texts["publication_allowed"] is False, "底本摘录不可公开")
    records = unique(raw_texts["records"], "source_id")
    require(set(records) == {w["version"]["primary_source_id"] for w in works}, "底本摘录覆盖不完整")
    require(all(r["text"] and r["access_scope"] == "backstage_only" for r in records.values()),
            "底本访问边界无效")
    return data
