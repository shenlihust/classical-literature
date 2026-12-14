"""按课标开头定位古代原文；仅生成候选，保留固定来源与索引。"""
import concurrent.futures
import csv
import json

from prepare_school_expansion import OUT, clean, fetch, plain

REV = "c2345d0abf2404b8b3601e4afc2e8fd12f90d6c8"


def main():
    entries = []
    for path in OUT.glob("curriculum-*-2025.tsv"):
        with path.open() as stream:
            entries.extend(csv.DictReader(stream, delimiter="\t"))
    files = ["guwen0-1000.json"] + [f"guwen{i*1000+1}-{(i+1)*1000}.json" for i in range(1, 10)]

    def read(filename):
        url = f"https://raw.githubusercontent.com/aopao/chinese-gushiwen/{REV}/guwen/{filename}"
        blob = fetch(url).decode("utf-8-sig")
        try:
            rows = json.loads(blob)
        except json.JSONDecodeError:
            rows = [json.loads(line) for line in blob.splitlines() if line.strip()]
        result = []
        for index, row in enumerate(rows):
            if row.get("dynasty") in {"近现代", "现代", "当代"}:
                continue
            body = clean(row.get("content", ""))
            matches = [e["title"] for e in entries if any(
                opening in plain(body) for opening in e["incipit"].split("|"))]
            if matches:
                result.append({"title": clean(row["title"]), "author": clean(row.get("writer", "")),
                               "dynasty": row.get("dynasty"), "body": body, "source_url": url,
                               "source_index": index, "matches": matches})
        return result

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        records = [row for part in pool.map(read, files) for row in part]
    (OUT / "supplements.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
    print(f"Collected {len(records)} ancient text references")


if __name__ == "__main__":
    main()
