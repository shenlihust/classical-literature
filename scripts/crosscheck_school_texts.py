"""候选正文交叉核对：只持久化匹配到的古代正文，不保存第三方译注。"""
from __future__ import annotations

import concurrent.futures
import difflib
import json
import re

from prepare_school_expansion import ALIASES, OUT, clean, fetch, plain

TITLE_ALIASES = {
    "望庐山瀑布·其二": "望庐山瀑布", "送孟浩然之广陵": "黄鹤楼送孟浩然之广陵",
    "下江陵": "早发白帝城", "前赤壁赋": "赤壁赋", "木兰辞": "木兰诗",
    "杂说四": "马说", "杂说（四）": "马说", "伯牙鼓琴": "伯牙绝弦",
    "人皆有不忍人之心": "人皆有不忍人之心", "大学之道": "大学之道",
}


def title_key(title):
    title = re.sub(r"[（(]节选[)）]", "", title)
    title = title.replace(" ", "").replace("·并序", "").replace("（并序）", "")
    return TITLE_ALIASES.get(title, title)


def without_variant_notes(value):
    return re.sub(r"[（(][^()（）]*(?:一作|通：|通:|版本)[^()（）]*[）)]", "", value)


def main():
    repo = "aopao/chinese-gushiwen"
    revision = json.loads(fetch(f"https://api.github.com/repos/{repo}/commits/master"))["sha"]
    files = ["guwen0-1000.json"] + [f"guwen{i*1000+1}-{(i+1)*1000}.json" for i in range(1, 10)]

    def read(filename):
        url = f"https://raw.githubusercontent.com/{repo}/{revision}/guwen/{filename}"
        blob = fetch(url).decode("utf-8-sig")
        try:
            values = json.loads(blob)
        except json.JSONDecodeError:
            values = [json.loads(line) for line in blob.splitlines() if line.strip()]
        return url, values

    references = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for url, values in pool.map(read, files):
            for index, item in enumerate(values):
                if item.get("dynasty") in {"近现代", "现代", "当代"}:
                    continue
                title, writer = clean(item["title"]), clean(item.get("writer", ""))
                references.append({"title": title, "author": ALIASES.get(writer, writer),
                                   "body": clean(item.get("content", "")), "source_url": url,
                                   "source_index": index, "dynasty": item.get("dynasty")})
    candidate = json.loads((OUT / "candidates.json").read_text())
    records, seen = [], set()
    for row in candidate["works"]:
        if row["key"] in seen:
            continue
        seen.add(row["key"])
        key = title_key(row["title"])
        text = plain(without_variant_notes("".join(row["body"])))
        matches = [ref for ref in references if
                   (title_key(ref["title"]) == key or key in ref["title"].split(" / ") or
                    key == title_key(ref["title"]).split("·")[0] or
                    (len(text) >= 16 and text[:24] in plain(without_variant_notes(ref['body'])))) and
                   (ref["author"] == row["author"] or row["collective"] or
                    row["author"] in {"左丘明", "刘向", "列御寇", "庄子", "孟子", "吕不韦", "荀子", "老子"})]
        ranked = sorted(matches, key=lambda r: difflib.SequenceMatcher(None, text, plain(without_variant_notes(r["body"])), autojunk=False).ratio(), reverse=True)
        best = ranked[0] if ranked else None
        ratio = difflib.SequenceMatcher(None, text, plain(without_variant_notes(best["body"])), autojunk=False).ratio() if best else 0
        records.append({"key": row["key"], "title": row["title"], "author": row["author"],
                        "candidate_length": len(text), "match_ratio": round(ratio, 4), "reference": best})
    (OUT / "crosscheck.json").write_text(json.dumps({"revision": revision, "records": records}, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"candidates": len(records), "matched": sum(r['reference'] is not None for r in records),
                      "exact": sum(r['match_ratio'] == 1 for r in records),
                      "needs_review": [f"{r['title']} | {r['author']} | {r['match_ratio']}" for r in records if r['match_ratio']<.98]},ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
