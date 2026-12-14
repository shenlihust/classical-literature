-- 仅用于已确认的 PostgreSQL 库及 schema；新库定义在 db/schema.sql。
CREATE TABLE textbook_volume (
    id TEXT PRIMARY KEY,
    publisher TEXT NOT NULL,
    subject TEXT NOT NULL,
    stage TEXT NOT NULL CHECK(stage IN ('primary','junior','senior')),
    grade INTEGER CHECK(grade BETWEEN 1 AND 9),
    volume TEXT NOT NULL,
    edition_note TEXT NOT NULL,
    source_url TEXT NOT NULL,
    checked_on DATE NOT NULL,
    CHECK ((stage='senior' AND grade IS NULL) OR (stage='primary' AND grade IS NOT NULL AND grade BETWEEN 1 AND 6)
           OR (stage='junior' AND grade IS NOT NULL AND grade BETWEEN 7 AND 9))
);
CREATE TABLE textbook_work (
    id TEXT PRIMARY KEY,
    textbook_volume_id TEXT NOT NULL REFERENCES textbook_volume(id),
    work_id TEXT NOT NULL,
    work_version_id TEXT NOT NULL,
    textbook_title TEXT NOT NULL,
    section_name TEXT NOT NULL,
    printed_page TEXT NOT NULL,
    selection_note TEXT NOT NULL,
    start_offset INTEGER,
    end_offset INTEGER,
    review_status TEXT NOT NULL CHECK(review_status IN ('draft','reviewing','published')),
    checked_on DATE NOT NULL,
    FOREIGN KEY(work_id,work_version_id) REFERENCES work_version(work_id,id),
    CHECK ((start_offset IS NULL AND end_offset IS NULL) OR
           (start_offset IS NOT NULL AND end_offset IS NOT NULL AND start_offset>=0 AND end_offset>start_offset)),
    UNIQUE(textbook_volume_id,work_id,textbook_title,section_name,printed_page)
);
CREATE INDEX textbook_work_work_id ON textbook_work(work_id);
CREATE INDEX textbook_volume_grade ON textbook_volume(stage,grade,volume);
