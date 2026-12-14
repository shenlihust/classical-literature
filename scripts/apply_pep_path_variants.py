"""Publish two PEP textbook readings while preserving the previous versions."""

import hashlib

from pep_textbook_scope import VOLUMES, is_standalone

from classical_literature.db import connect

VARIANTS = (
    {
        "work": "REF-0907921c22f36ba1f9db", "year": "2018",
        "old": "意匠惨澹经营中", "new": "意匠惨淡经营中", "reading": "dàn", "char_index": 3,
        "title": "丹青引赠曹将军霸（摘句）", "volume": "pep-junior-9b-2018", "page": "80",
        "section": "第四单元·第14课·山水画的意境", "source": "pep:junior-9b-2018",
        "url": "https://book.pep.com.cn/1311001302181/mobile/index.html",
        "start_phrase": "意匠惨淡经营中", "end_phrase": "意匠惨淡经营中",
    },
    {
        "work": "W18", "year": "2018", "old_version": "W18-v1", "copy_quotes": True,
        "allow_existing_textbook": True,
        "old": "鸡鸣桑树巅", "new": "鸡鸣桑树颠", "reading": "diān", "char_index": 4,
        "title": "归园田居（其一）（摘句）", "volume": "pep-junior-9b-2018", "page": "83",
        "section": "第四单元·第15课·无言之美", "source": "pep:junior-9b-2018",
        "url": "https://book.pep.com.cn/1311001302181/mobile/index.html",
        "start_phrase": "方宅十余亩", "end_phrase": "鸡鸣桑树颠",
    },
    {
        "work": "SCH-4d44e49dafbaeebcf899", "year": "2019",
        "old": "树头花落", "new": "树头新绿", "reading": "xīn", "char_index": 2,
        "second_char_index": 3, "second_reading": "lǜ",
        "title": "宿新市徐公店", "volume": "pep-primary-4b-2019", "page": "2",
        "section": "第一单元·第1课·古诗词三首", "source": "pep:primary-4b-2019",
        "url": "https://book.pep.com.cn/1211001402191/mobile/index.html",
    },
    {
        "work": "SCH-a64795b18c747f380d1e", "year": "2019",
        "old": "银铮", "new": "银钲", "reading": "zhēng", "char_index": 1,
        "title": "稚子弄冰", "volume": "pep-primary-5b-2019", "page": "2",
        "section": "第一单元·第1课·古诗三首", "source": "pep:primary-5b-2019",
        "url": "https://book.pep.com.cn/1211001502191/mobile/index.html",
    },
    {
        "work": "SCH-29e069992a5e3ea759c3",
        "old": "只缘", "new": "自缘", "reading": "zì", "char_index": 0,
        "title": "登飞来峰", "volume": "pep-junior-7b-2024", "page": "134",
        "section": "第五单元·第20课·古代诗歌五首",
        "source": "pep:junior-7b-2024", "url": "https://book.pep.com.cn/1311001102241/mobile/index.html",
    },
    {
        "work": "SCH-9c763bc312bb6a5ba575",
        "old": "曲径", "new": "竹径", "reading": "zhú", "char_index": 0,
        "title": "题破山寺后禅院", "volume": "pep-junior-8b-2024", "page": "156",
        "section": "课外古诗词诵读", "source": "pep:junior-8b-2024",
        "url": "https://book.pep.com.cn/1311001202251/mobile/index.html",
    },
    {
        "work": "SCH-77b37672420bf250e621",
        "old": "祇辱", "new": "只辱", "reading": "zhǐ", "char_index": 0,
        "title": "马说", "volume": "pep-junior-8b-2024", "page": "140–141",
        "section": "第六单元·第23课", "source": "pep:junior-8b-2024",
        "url": "https://book.pep.com.cn/1311001202251/mobile/index.html",
    },
    {
        "work": "SCH-c63209361c323a68e6ea",
        "old": "馀杯", "new": "余杯", "reading": "yú", "char_index": 0,
        "title": "客至", "volume": "pep-senior-selective-c-2019", "page": "116",
        "section": "古诗词诵读", "source": "pep:senior-selective-c-2019",
        "url": "https://book.pep.com.cn/1411001126201/mobile/index.html",
    },
    {
        "work": "SCH-33f0ee5013f52a10bdbd",
        "old": "正入", "new": "政入", "reading": "zhèng", "char_index": 0,
        "extra_old": "放过", "extra_new": "放出", "extra_reading": "chū", "extra_char_index": 1,
        "title": "过松源晨炊漆公店（其五）", "volume": "pep-junior-7b-2024", "page": "175",
        "section": "课外古诗词诵读", "source": "pep:junior-7b-2024",
        "url": "https://book.pep.com.cn/1311001102241/mobile/index.html",
    },
    {
        "work": "SCH-817df832f0b73ba882b4",
        "old": "谈讌", "new": "谈宴", "reading": "yàn", "char_index": 1,
        "title": "短歌行", "volume": "pep-senior-required-a-2019", "page": "58",
        "section": "第三单元·第7课", "source": "pep:senior-required-a-2019",
        "url": "https://book.pep.com.cn/1411001117191/mobile/index.html",
    },
    {
        "work": "REF-646616a24f360080a146",
        "old": "班白", "new": "斑白", "reading": "bān", "char_index": 0,
        "title": "桃花源诗（节选）", "volume": "pep-junior-8b-2024", "page": "65",
        "section": "第三单元·第9课·思考探究积累", "source": "pep:junior-8b-2024",
        "url": "https://book.pep.com.cn/1311001202251/mobile/index.html",
        "start_phrase": "相命肆农耕", "end_phrase": "斑白欢游诣。",
    },
    {
        "work": "SCH-90d167c6cd0baa3f5f41",
        "old": "子颖", "new": "子颍", "reading": "yǐng", "char_index": 1,
        "title": "登泰山记", "volume": "pep-senior-required-a-2019", "page": "120–121",
        "section": "第七单元·第16课", "source": "pep:senior-required-a-2019",
        "url": "https://book.pep.com.cn/1411001117191/mobile/index.html",
    },
    {
        "work": "SCH-aba9ccfc81db5bb8115a",
        "old": "庭堦", "new": "庭阶", "reading": "jiē", "char_index": 1,
        "title": "项脊轩志", "volume": "pep-senior-selective-c-2019", "page": "74–75",
        "section": "第三单元·第9课·选段一", "source": "pep:senior-selective-c-2019",
        "url": "https://book.pep.com.cn/1411001126201/mobile/index.html",
        "start_phrase": "项脊轩，旧南阁子也。", "end_phrase": "殆有神护者。",
        "second_start": "余既为此志", "second_end": "今已亭亭如盖矣。",
    },
    {
        "work": "W03", "old_version": "W03-v1", "copy_quotes": True,
        "old": "不复醒", "new": "不愿醒", "reading": "yuàn", "char_index": 1,
        "title": "将进酒", "volume": "pep-senior-selective-a-2019", "page": "105",
        "section": "古诗词诵读", "source": "pep:senior-selective-a-2019",
        "url": "https://book.pep.com.cn/1411001124201/mobile/index.html",
    },
)


def insert(db, table, row):
    columns = list(row)
    db.execute(
        f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
        tuple(row[k] for k in columns),
    )


def apply(db, item):
    wid = item["work"]
    year = item.get("year", "2019" if item["volume"].startswith("pep-senior-") else "2024")
    old_id, new_id = item.get("old_version", f"{wid}:v1"), f"{wid}:pep-{year}-v2"
    old, new = item["old"], item["new"]
    extra_old, extra_new = item.get("extra_old", ""), item.get("extra_new", "")

    def replace(value):
        value = value.replace(old, new)
        return value.replace(extra_old, extra_new) if extra_old else value

    assert db.execute("SELECT preferred_version_id FROM work WHERE id=?", (wid,)).fetchone()[0] == old_id
    if not item.get("copy_quotes"):
        assert db.execute("SELECT count(*) FROM work_quote WHERE work_version_id=?", (old_id,)).fetchone()[0] == 0
    if not item.get("allow_existing_textbook"):
        assert db.execute("SELECT count(*) FROM textbook_work WHERE work_id=?", (wid,)).fetchone()[0] == 0
    version = dict(db.execute("SELECT * FROM work_version WHERE id=?", (old_id,)).fetchone())
    assert version["display_text"].count(old) == 1
    if not db.execute("SELECT 1 FROM source_document WHERE id=?", (item["source"],)).fetchone():
        volume = db.execute("SELECT stage,volume,edition_note FROM textbook_volume WHERE id=?", (item["volume"],)).fetchone()
        if volume["stage"] == "senior":
            title = "普通高中教科书语文" + volume["volume"]
        elif item["volume"].startswith("pep-primary-4b"):
            title = "义务教育教科书语文四年级下册"
        elif item["volume"].startswith("pep-primary-5b"):
            title = "义务教育教科书语文五年级下册"
        else:
            title = "义务教育教科书语文七年级下册"
        insert(db, "source_document", {"id": item["source"], "source_id": "pep:official",
               "title": title, "url": item["url"], "version": volume["edition_note"],
               "capture_kind": "online_reader", "checked_on": "2026-10-29", "metadata_json": "{}"})
    citation = f"{item['source']}:p{item['page']}"
    insert(db, "citation", {"id": citation, "source_document_id": item["source"],
           "locator": f"第{item['page']}页，{item['section']}", "retrieved_at": "2026-10-29"})
    version.update(id=new_id, version_label="人教社教材用字", source_document_id=item["source"],
                   display_text=replace(version["display_text"]), revision=2,
                   transform_note=f"依据人教社教材第{item['page']}页校对用字；原版本保留。仍待人工终审。")
    insert(db, "work_version", version)
    segments = [dict(s) for s in db.execute(
        "SELECT * FROM segment WHERE work_version_id=? ORDER BY CASE WHEN parent_segment_id IS NULL THEN 0 ELSE 1 END,ordinal", (old_id,)
    )]
    mapping = {s["id"]: f"{s['id']}:pep2024" for s in segments}
    target = None
    extra_target = None
    for segment in segments:
        prior_id = segment["id"]
        if segment["kind"] == "sentence" and old in segment["text"]:
            target = (mapping[prior_id], segment["text"].index(old))
        if extra_old and segment["kind"] == "sentence" and extra_old in segment["text"]:
            extra_target = (mapping[prior_id], segment["text"].index(extra_old))
        segment.update(id=mapping[prior_id], work_version_id=new_id,
                       parent_segment_id=mapping.get(segment["parent_segment_id"]),
                       text=replace(segment["text"]))
        insert(db, "segment", segment)
        insert(db, "text_revision_mapping", {"old_segment_id": prior_id, "new_segment_id": segment["id"],
               "mapping_status": "mapped", "review_note": "教材异文等长替换。"})
    assert target is not None
    if item.get("copy_quotes"):
        for quote in db.execute("SELECT * FROM work_quote WHERE work_version_id=?", (old_id,)).fetchall():
            row = dict(quote)
            previous = row["id"]
            row.update(id=f"{previous}:pep{year}", work_version_id=new_id, text=replace(row["text"]))
            insert(db, "work_quote", row)
            for anchor in db.execute("SELECT * FROM work_quote_anchor WHERE quote_id=?", (previous,)).fetchall():
                anchor = dict(anchor)
                anchor.update(quote_id=row["id"], work_version_id=new_id, segment_id=mapping[anchor["segment_id"]])
                insert(db, "work_quote_anchor", anchor)
    for p in db.execute("SELECT p.* FROM pronunciation p JOIN segment s ON s.id=p.segment_id WHERE s.work_version_id=?", (old_id,)).fetchall():
        row = dict(p)
        row.update(id=f"{row['id']}:pep2024", segment_id=mapping[row["segment_id"]])
        if row["segment_id"] == target[0] and row["start_offset"] == target[1] + item["char_index"]:
            assert row["character"] == old[item["char_index"]]
            row.update(character=new[item["char_index"]], reading=item["reading"])
        if "second_char_index" in item and row["segment_id"] == target[0] and row["start_offset"] == target[1] + item["second_char_index"]:
            idx = item["second_char_index"]
            assert row["character"] == old[idx]
            row.update(character=new[idx], reading=item["second_reading"])
        if extra_target and row["segment_id"] == extra_target[0] and row["start_offset"] == extra_target[1] + item["extra_char_index"]:
            assert row["character"] == extra_old[item["extra_char_index"]]
            row.update(character=extra_new[item["extra_char_index"]], reading=item["extra_reading"])
        insert(db, "pronunciation", row)
    for content in db.execute("SELECT * FROM teaching_content WHERE work_version_id=?", (old_id,)).fetchall():
        row = dict(content)
        prior_id = row["id"]
        row.update(id=f"{prior_id}:pep2024", work_version_id=new_id)
        if row["term"] and wid == "SCH-4d44e49dafbaeebcf899":
            row["term"] = row["term"].replace(old, new)
        elif row["term"]:
            row["term"] = row["term"].replace(old[item["char_index"]], new[item["char_index"]])
            if extra_old:
                row["term"] = row["term"].replace(extra_old, extra_new)
        row["content"] = replace(row["content"])
        if wid == "SCH-9c763bc312bb6a5ba575":
            row["content"] = row["content"].replace("弯曲的小路", "竹林中的小路")
        if wid == "SCH-4d44e49dafbaeebcf899":
            row["content"] = row["content"].replace("花落未成阴", "新绿未成阴")
            row["content"] = row["content"].replace("树花已落而叶荫未成", "树头新叶初生而叶荫未成")
            row["content"] = row["content"].replace("树枝上的花已经落了，叶子还没有长得浓密成荫", "树枝上的新叶刚长出，还没有长得浓密成荫")
        insert(db, "teaching_content", row)
        for evidence in db.execute("SELECT * FROM teaching_evidence WHERE teaching_content_id=?", (prior_id,)).fetchall():
            evidence = dict(evidence)
            evidence["teaching_content_id"] = row["id"]
            insert(db, "teaching_evidence", evidence)
        for anchor in db.execute("SELECT * FROM teaching_anchor WHERE teaching_content_id=?", (prior_id,)).fetchall():
            anchor = dict(anchor)
            anchor.update(teaching_content_id=row["id"], work_version_id=new_id,
                          segment_id=mapping[anchor["segment_id"]])
            insert(db, "teaching_anchor", anchor)
    note = f"{wid}:pep2024:variant"
    extra_note = f"另有“{extra_new}”与“{extra_old}”的不同写法。" if extra_old else ""
    insert(db, "teaching_content", {"id": note, "work_version_id": new_id, "kind": "annotation", "term": new,
           "content": f"人教社教材作“{new}”，另有“{old}”的写法。{extra_note}本库保留此前版本。",
           "method": "editorial_source_comparison", "revision": 1, "status": "published"})
    insert(db, "teaching_anchor", {"teaching_content_id": note, "work_version_id": new_id,
           "segment_id": target[0], "start_offset": target[1], "end_offset": target[1] + len(new), "sequence": 0})
    insert(db, "teaching_evidence", {"teaching_content_id": note, "citation_id": citation, "note": "教材用字依据"})
    insert(db, "work_version_source", {"work_version_id": new_id, "source_document_id": item["source"],
           "role": "primary", "citation_id": citation, "editorial_note": "教材用字"})
    db.execute("UPDATE work SET preferred_version_id=?,revision=revision+1 WHERE id=? AND preferred_version_id=?", (new_id, wid, old_id))
    if item["volume"] in VOLUMES and not is_standalone(item["volume"], wid, item["section"], item["page"]):
        return len(version["display_text"])
    ident = "tw-" + hashlib.sha256("|".join([item["volume"], wid, item["title"], item["section"], item["page"]]).encode()).hexdigest()[:24]
    start = version["display_text"].index(item["start_phrase"]) if item.get("start_phrase") else 0
    end = (version["display_text"].index(item["end_phrase"]) + len(item["end_phrase"])
           if item.get("end_phrase") else len(version["display_text"]))
    insert(db, "textbook_work", {"id": ident, "textbook_volume_id": item["volume"], "work_id": wid,
           "work_version_id": new_id, "textbook_title": item["title"], "section_name": item["section"],
           "printed_page": item["page"], "selection_note": f"教材作“{new}”，另有“{old}”异文。{extra_note}",
           "start_offset": start, "end_offset": end, "review_status": "published", "checked_on": "2026-10-29"})
    if item.get("second_start"):
        second_section = item["section"].replace("选段一", "选段二")
        second_id = "tw-" + hashlib.sha256("|".join([item["volume"], wid, item["title"], second_section, item["page"]]).encode()).hexdigest()[:24]
        start = version["display_text"].index(item["second_start"])
        end = version["display_text"].index(item["second_end"], start) + len(item["second_end"])
        insert(db, "textbook_work", {"id": second_id, "textbook_volume_id": item["volume"], "work_id": wid,
               "work_version_id": new_id, "textbook_title": item["title"], "section_name": second_section,
               "printed_page": item["page"], "selection_note": "教材选后补段；中间未选段及库内版本说明不在教材选文中。",
               "start_offset": start, "end_offset": end, "review_status": "published", "checked_on": "2026-10-29"})
    return len(version["display_text"])


def main():
    with connect() as db:
        assert tuple(db.execute("SELECT current_database(),current_schema()").fetchone()) == ("classical_literature", "public")
        db.begin_import()
        for item in VARIANTS:
            current = db.execute("SELECT preferred_version_id FROM work WHERE id=?", (item["work"],)).fetchone()[0]
            year = item.get("year", "2019" if item["volume"].startswith("pep-senior-") else "2024")
            if current == f"{item['work']}:pep-{year}-v2":
                print(item["title"], "已处理")
                continue
            print(item["title"], apply(db, item))
        db.check_constraints()
        db.commit()


if __name__ == "__main__":
    main()
