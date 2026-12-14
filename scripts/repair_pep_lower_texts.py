"""Create source-aligned immutable versions of lower-term textbook works."""

import difflib
import hashlib

from apply_pep_path_variants import insert
from pypinyin import Style, lazy_pinyin

from classical_literature.db import connect

ITEMS = [
    dict(work="SCH-e853deb381d02aaf170b", volume="pep-primary-5b-2019", title="杨氏之子", section="第八单元·第21课", page="108",
         replacements=[("此是君家果。\n“儿", "此是君家果。”\n儿")],
         segment_replacements=[("此是君家果。", "此是君家果。”"), ("“儿应声", "儿应声")],
         note="依据教材修正原版本错位的引号。"),
    dict(work="SCH-f74c56ef436c5c5cd80f", volume="pep-primary-6b-2019", title="两小儿辩日", section="第五单元·第14课·文言文二则", page="81",
         replacements=[("见两小儿辩日", "见两小儿辩斗"), ("一儿以日初出远，而日中时近也。", "一儿曰：“我以日初出远，而日中时近也。”")],
         note="教材作‘辩斗’及‘一儿曰：我以……’，原版本作‘辩日’且缺少对话提示；原版本保留。"),
    dict(work="SCH-54c63a34af6e7eb25937", volume="pep-junior-9b-2018", title="曹刿论战", section="第六单元·第20课", page="124–125",
         replacements=[("小惠未徧", "小惠未遍"), ("（徧同：遍)", "")],
         note="教材正文作‘小惠未遍’；原版本作‘徧’，并将通假提示误入正文。"),
    dict(work="SCH-acb0b8f02d990519fb91", volume="pep-junior-9b-2018", title="陈涉世家", section="第六单元·第22课", page="129–131",
         replacements=[("宁nìng", "宁"), ("蕲qí", "蕲"), ("社稷jì", "社稷")],
         end="杀之以应陈涉。", note="正文移除误混入的拼音；教材选自开头至‘杀之以应陈涉’。"),
    dict(work="SCH-f1d6157a62e7d0a29e95", volume="pep-primary-6b-2019", title="浣溪沙", section="古诗词诵读·第9首", page="119",
         preface="游蕲水清泉寺，寺临兰溪，溪水西流。", note="依据教材补入词前小序。"),
    dict(work="SCH-396bd673113d9c5c2649", volume="pep-junior-9b-2018", title="定风波", section="课外古诗词诵读（一）", page="69",
         preface="三月七日，沙湖道中遇雨。雨具先去，同行皆狼狈，余独不觉。已而遂晴，故作此词。", note="依据教材补入词前小序。"),
]


def transform(text, replacements):
    for old, new in replacements:
        text = text.replace(old, new)
    return text


def boundaries(old, new):
    """Map boundaries from old text to new text in Unicode code points."""
    result = [None] * (len(old) + 1)
    for op, a, b, c, e in difflib.SequenceMatcher(a=old, b=new, autojunk=False).get_opcodes():
        if op == "equal":
            for i in range(b - a + 1):
                result[a + i] = c + i
        elif op in {"replace", "delete"}:
            for i in range(a, b + 1):
                result[i] = c + round((i - a) * (e - c) / (b - a))
        else:
            result[a] = e
    assert all(x is not None for x in result)
    return result


def run_item(db, item):
    wid = item["work"]
    old_id, new_id = f"{wid}:v1", f"{wid}:pep-lower-v2"
    current = db.execute("SELECT preferred_version_id FROM work WHERE id=?", (wid,)).fetchone()[0]
    if current == new_id or (wid == "SCH-f1d6157a62e7d0a29e95" and current == f"{wid}:pep-lower-v3"):
        return
    assert current == old_id
    assert db.execute("SELECT count(*) FROM work_quote WHERE work_version_id=?", (old_id,)).fetchone()[0] == 0
    volume = db.execute("SELECT * FROM textbook_volume WHERE id=?", (item["volume"],)).fetchone()
    source = "pep:" + item["volume"].removeprefix("pep-")
    if not db.execute("SELECT 1 FROM source_document WHERE id=?", (source,)).fetchone():
        insert(db, "source_document", dict(id=source, source_id="pep:official", title="义务教育教科书语文" + str(volume["grade"]) + "年级下册",
               url=volume["source_url"], version=volume["edition_note"], capture_kind="online_reader", checked_on="2026-10-29", metadata_json="{}"))
    citation = f"{source}:repair:{item['page']}"
    insert(db, "citation", dict(id=citation, source_document_id=source, locator=f"第{item['page']}页，{item['title']}", retrieved_at="2026-10-29"))
    version = dict(db.execute("SELECT * FROM work_version WHERE id=?", (old_id,)).fetchone())
    for old, _ in item.get("replacements", []):
        assert version["display_text"].count(old) == 1, (wid, old)
    new_text = transform(version["display_text"], item.get("replacements", []))
    if item.get("preface"):
        new_text = item["preface"] + "\n" + new_text
    version.update(id=new_id, source_document_id=source, version_label="人教社教材校对版本", display_text=new_text,
                   revision=2, transform_note=item["note"] + " 原版本保留；仍待人工终审。")
    insert(db, "work_version", version)
    segments = [dict(s) for s in db.execute("SELECT * FROM segment WHERE work_version_id=? ORDER BY CASE WHEN parent_segment_id IS NULL THEN 0 ELSE 1 END,ordinal", (old_id,))]
    original_segments = {s["id"]: dict(s) for s in segments}
    mapping = {s["id"]: f"{s['id']}:pep-lower" for s in segments}
    ranges = {}
    for segment in segments:
        sid, old_text = segment["id"], segment["text"]
        replacements = item.get("segment_replacements", item.get("replacements", []))
        new_segment = transform(old_text, replacements) if segment["kind"] != "title" else old_text
        ranges[sid] = boundaries(old_text, new_segment)
        segment.update(id=mapping[sid], work_version_id=new_id, parent_segment_id=mapping.get(segment["parent_segment_id"]), text=new_segment)
        if item.get("preface") and segment["parent_segment_id"] is None and segment["kind"] != "title":
            segment["ordinal"] += 1
        insert(db, "segment", segment)
        insert(db, "text_revision_mapping", dict(old_segment_id=sid, new_segment_id=segment["id"], mapping_status="mapped", review_note=item["note"]))
    if item.get("preface"):
        parent = f"{wid}:pep-lower:preface"
        insert(db, "segment", dict(id=parent, work_version_id=new_id, parent_segment_id=None, kind="paragraph", ordinal=1, text=item["preface"]))
        insert(db, "segment", dict(id=parent+":s1", work_version_id=new_id, parent_segment_id=parent, kind="sentence", ordinal=0, text=item["preface"]))
    for p in db.execute("SELECT p.* FROM pronunciation p JOIN segment s ON s.id=p.segment_id WHERE s.work_version_id=?", (old_id,)).fetchall():
        row = dict(p)
        sid, start = row["segment_id"], row["start_offset"]
        new_start, new_end = ranges[sid][start], ranges[sid][start + 1]
        if new_end - new_start != 1:
            continue
        text = transform(original_segments[sid]["text"], item.get("segment_replacements", item.get("replacements", [])))
        character = text[new_start]
        if not "\u3400" <= character <= "\u9fff":
            continue
        if character != row["character"]:
            row["character"] = character
            row["reading"] = lazy_pinyin(character, style=Style.TONE)[0]
        row.update(id=f"{row['id']}:pep-lower", segment_id=mapping[sid], start_offset=new_start, end_offset=new_end)
        insert(db, "pronunciation", row)
    for content in db.execute("SELECT * FROM teaching_content WHERE work_version_id=?", (old_id,)).fetchall():
        row = dict(content)
        prior = row["id"]
        row.update(id=f"{prior}:pep-lower", work_version_id=new_id)
        if wid == "SCH-54c63a34af6e7eb25937" and row["kind"] == "translation":
            row["content"] = row["content"].replace("（前文“徧”同“遍”。）", "")
        insert(db, "teaching_content", row)
        for e in db.execute("SELECT * FROM teaching_evidence WHERE teaching_content_id=?", (prior,)).fetchall():
            e = dict(e)
            e["teaching_content_id"] = row["id"]
            insert(db, "teaching_evidence", e)
        for a in db.execute("SELECT * FROM teaching_anchor WHERE teaching_content_id=?", (prior,)).fetchall():
            a = dict(a)
            sid = a["segment_id"]
            a.update(teaching_content_id=row["id"], work_version_id=new_id, segment_id=mapping[sid],
                     start_offset=ranges[sid][a["start_offset"]], end_offset=ranges[sid][a["end_offset"]])
            assert a["end_offset"] > a["start_offset"], (wid, prior)
            insert(db, "teaching_anchor", a)
    insert(db, "work_version_source", dict(work_version_id=new_id, source_document_id=source, role="primary", citation_id=citation, editorial_note=item["note"]))
    db.execute("UPDATE work SET preferred_version_id=?,revision=revision+1 WHERE id=? AND preferred_version_id=?", (new_id, wid, old_id))
    old_association = db.execute("SELECT id FROM textbook_work WHERE textbook_volume_id=? AND work_id=?", (item["volume"], wid)).fetchone()
    end = new_text.index(item["end"]) + len(item["end"]) if item.get("end") else len(new_text)
    if old_association:
        db.execute("UPDATE textbook_work SET work_version_id=?,start_offset=0,end_offset=?,selection_note=? WHERE id=?", (new_id, end, item["note"], old_association[0]))
    else:
        key = "|".join((item["volume"], wid, item["title"], item["section"], item["page"]))
        ident = "tw-" + hashlib.sha256(key.encode()).hexdigest()[:24]
        insert(db, "textbook_work", dict(id=ident, textbook_volume_id=item["volume"], work_id=wid, work_version_id=new_id,
               textbook_title=item["title"], section_name=item["section"], printed_page=item["page"], selection_note=item["note"],
               start_offset=0, end_offset=end, review_status="published", checked_on="2026-10-29"))
    assert db.execute("SELECT count(*) FROM pronunciation p JOIN segment s ON s.id=p.segment_id WHERE s.work_version_id=? AND substring(s.text from p.start_offset+1 for 1)<>p.character", (new_id,)).fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM teaching_anchor a JOIN segment s ON s.id=a.segment_id WHERE a.work_version_id=? AND a.end_offset>length(s.text)", (new_id,)).fetchone()[0] == 0
    print(item["title"], len(new_text), end)


def main():
    with connect() as db:
        assert tuple(db.execute("SELECT current_database(),current_schema()").fetchone()) == ("classical_literature", "public")
        db.begin_import()
        for item in ITEMS:
            run_item(db, item)
        db.check_constraints()
        db.commit()


if __name__ == "__main__":
    main()
