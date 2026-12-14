"""将已核对的年表编辑稿转换为可审核补丁；只输出，不直接写内容包。"""
import csv
import difflib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "data/samples/v1"
AUTHORS = {
    "P01": ("苏轼", "53906"), "P02": ("苏辙", "597591"),
    "P03": ("苏洵", "597274"), "P04": ("范仲淹", "176112"),
    "P06": ("李白", "1043"), "P07": ("杜甫", "63508"),
    "P08": ("王维", "37558"), "P09": ("欧阳修", "127825"),
    "P10": ("陶渊明", "53944"), "P11": ("韩愈", "127407"),
}


def patch(name, value):
    path = PACKAGE / name
    old = path.read_text()
    new = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if old != new:
        diff = list(difflib.unified_diff(old.splitlines(True), new.splitlines(True), n=20))[2:]
        print(f"*** Update File: {path}")
        for line in diff:
            print("@@" if line.startswith("@@") else line, end="\n" if line.startswith("@@") else "")


def main():
    people = json.loads((PACKAGE / "people.json").read_text())
    sources = json.loads((PACKAGE / "sources.json").read_text())
    existing_sources = {s["id"] for s in sources["sources"]}
    for pid, (name, lemma) in AUTHORS.items():
        sid = "TL" + pid
        if sid not in existing_sources:
            sources["sources"].append({
                "id": sid, "title": f"百度百科·{name}·人物生平",
                "url": f"https://bkso.baidu.com/item/{name}/{lemma}", "version": None,
                "locator": "人物生平；具体小节与年份见事件证据",
                "usage_note": "仅提取纪年事实并独立概括，非逐字转载。异说与未实际到任地点不强行确定。",
                "checked_on": "2026-10-24", "capture_kind": "page_read", "snapshot_complete": False,
            })
    with (ROOT / "data/editorial/timeline-enrichment.tsv").open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    special = [
        ("P01", "1082", "赤壁夜游与赋作", "黄州", "前赤壁赋记壬戌之秋；这里是黄州赤壁。", "SW10", "正文壬戌之秋及创作背景", "W10"),
        ("P01", "1083", "夜游承天寺", "黄州", "与张怀民步月，文中自记元丰六年。", "SW11", "正文元丰六年十月十二日夜", "W11"),
        ("P02", "1057", "上书韩琦", "汴京", "进士及第后呈上上枢密韩太尉书。", "TLP02", "三苏游京：嘉祐二年", "W12"),
    ]
    for pid, year, title, place, desc, sid, section, work in special:
        rows.append(dict(person_ids=pid, year=year, title=title, places=place,
                         description=desc, section=section, work_ids=work, source_id=sid))
    existing_events = {e["id"] for e in people["events"]}
    places = {p["id"]: p for p in people.get("places", [])}
    for i, r in enumerate(rows, 1):
        eid = f"TL{i:03}"
        if eid in existing_events:
            continue
        years = [int(y) for y in r["year"].split("-")]
        pids = r["person_ids"].split(",")
        sid = r.get("source_id") or "TL" + pids[0]
        location_ids = []
        for name in filter(None, r["places"].split(",")):
            key = "place:" + name
            places[key] = {"id": key, "historical_name": name, "modern_label": None,
                           "certainty": "text_attested"}
            location_ids.append(key)
        people["events"].append({
            "id": eid, "title": r["title"], "description": r["description"],
            "date": {"year_min": years[0], "year_max": years[-1], "month": None, "day": None,
                     "precision": "year" if len(years) == 1 else "range",
                     "calendar": "common_era_year", "source_id": sid},
            "person_ids": pids, "source_ids": [sid],
            "evidence": [{"source_id": sid, "locator": f'{r["section"]}；{r["year"]}年'}],
            "place_ids": location_ids, "work_ids": list(filter(None, r["work_ids"].split(","))),
            "time_semantics": "event", "status": "draft",
        })
    people["places"] = list(places.values())
    print("*** Begin Patch")
    patch("sources.json", sources)
    patch("people.json", people)
    print("*** End Patch")


if __name__ == "__main__":
    main()
