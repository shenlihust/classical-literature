"""Import the four-lower textbook's Mao poem from a school PDF mirror.

The authoritative match was checked against the publisher's reader p. 14.
Run with: uv run --with pypdf python scripts/import_pep_mao_yongmei.py /path/to/pep4b.pdf
"""

import hashlib
import re
import sys

from apply_pep_path_variants import insert
from pypdf import PdfReader
from pypinyin import Style, lazy_pinyin

from classical_literature.db import connect

WID = "pep-work:mao-yongmei-4b"
VID = f"{WID}:v1"
SOURCE = "pep:primary-4b-2019"
CITATION = f"{SOURCE}:p14-yongmei"
AUTHOR = "school-author:c6f5171800f78ff3803356de"


def main():
    page = PdfReader(sys.argv[1]).pages[18].extract_text()
    assert "卜算子·咏梅\n毛泽东\n" in page
    raw = page.split("卜算子·咏梅\n毛泽东\n", 1)[1].split("\n14\n", 1)[0]
    raw = re.sub(r"\n[a-zA-Z]+\n", "", raw)
    lines = [re.sub(r"[^\u3400-\u9fff，。！？]", "", line) for line in raw.splitlines()]
    lines = [line for line in lines if line]
    assert len(lines) == 8 and lines[0].startswith("风雨送春归") and lines[-1].endswith("丛中笑。")
    paragraphs = ["".join(lines[:4]), "".join(lines[4:])]
    body = "\n".join(paragraphs)
    with connect() as db:
        assert tuple(db.execute("SELECT current_database(),current_schema()").fetchone()) == ("classical_literature", "public")
        db.begin_import()
        assert not db.execute("SELECT 1 FROM work WHERE id=?", (WID,)).fetchone()
        assert db.execute("SELECT status FROM person WHERE id=?", (AUTHOR,)).fetchone()[0] == "published"
        insert(db, "citation", dict(id=CITATION, source_document_id=SOURCE, locator="第14页，语文园地一·日积月累", retrieved_at="2026-10-29"))
        insert(db, "work", dict(id=WID, display_title="卜算子·咏梅", kind="ci", preferred_version_id=None, status="published", revision=1))
        insert(db, "work_version", dict(id=VID, work_id=WID, version_label="人教社教材版本", source_document_id=SOURCE,
               display_text=body, script="Hans", transform_note="据人教社四年级下册第14页核对，待人工终审。", revision=1, status="published", review_status="ai_reviewed"))
        insert(db, "work_version_source", dict(work_version_id=VID, source_document_id=SOURCE, role="primary", citation_id=CITATION, editorial_note="教材第14页"))
        insert(db, "work_authorship", dict(work_id=WID, person_id=AUTHOR, role="author", certainty="confirmed", citation_id=CITATION, display_order=0))
        insert(db, "segment", dict(id=WID+":title", work_version_id=VID, parent_segment_id=None, kind="title", ordinal=0, text="卜算子·咏梅"))
        for index, paragraph in enumerate(paragraphs, 1):
            parent = f"{WID}:p{index}"
            insert(db, "segment", dict(id=parent, work_version_id=VID, parent_segment_id=None, kind="paragraph", ordinal=index, text=paragraph))
            for ordinal, line in enumerate(lines[(index-1)*4:index*4]):
                sid = f"{parent}:s{ordinal+1}"
                insert(db, "segment", dict(id=sid, work_version_id=VID, parent_segment_id=parent, kind="sentence", ordinal=ordinal, text=line))
                readings = lazy_pinyin(line, style=Style.TONE, errors=lambda value: list(value))
                assert len(readings) == len(line)
                for offset, char in enumerate(line):
                    if "\u3400" <= char <= "\u9fff":
                        insert(db, "pronunciation", dict(id=f"{sid}:p{offset}", segment_id=sid, start_offset=offset, end_offset=offset+1,
                               character=char, reading=readings[offset], scheme="pinyin_tone_mark", method="dictionary_context_draft", note="自动注音，待人工校核。", status="published"))
        db.execute("UPDATE work SET preferred_version_id=? WHERE id=?", (VID, WID))
        key = "|".join(("pep-primary-4b-2019", WID, "卜算子·咏梅", "第一单元·日积月累", "14"))
        ident = "tw-" + hashlib.sha256(key.encode()).hexdigest()[:24]
        insert(db, "textbook_work", dict(id=ident, textbook_volume_id="pep-primary-4b-2019", work_id=WID, work_version_id=VID,
               textbook_title="卜算子·咏梅", section_name="第一单元·日积月累", printed_page="14", selection_note="教材署毛泽东；与陆游同词牌同题的作品区分。",
               start_offset=0, end_offset=len(body), review_status="published", checked_on="2026-10-29"))
        db.check_constraints()
        db.commit()
    print("已导入教材作品及关联，正文码点数", len(body))


if __name__ == "__main__":
    main()
