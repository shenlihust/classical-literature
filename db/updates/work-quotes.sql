CREATE TABLE IF NOT EXISTS work_quote (
    id TEXT PRIMARY KEY,
    work_version_id TEXT NOT NULL REFERENCES work_version(id),
    text TEXT NOT NULL CHECK(length(text)>0),
    selection_note TEXT NOT NULL CHECK(length(selection_note)>0),
    status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn')),
    UNIQUE(id,work_version_id)
);
CREATE TABLE IF NOT EXISTS work_quote_anchor (
    quote_id TEXT NOT NULL,
    work_version_id TEXT NOT NULL,
    segment_id TEXT NOT NULL,
    sequence INTEGER NOT NULL CHECK(sequence>=0),
    start_offset INTEGER NOT NULL CHECK(start_offset>=0),
    end_offset INTEGER NOT NULL CHECK(end_offset>start_offset),
    PRIMARY KEY(quote_id,sequence),
    FOREIGN KEY(quote_id,work_version_id) REFERENCES work_quote(id,work_version_id),
    FOREIGN KEY(segment_id,work_version_id) REFERENCES segment(id,work_version_id)
);
CREATE INDEX IF NOT EXISTS work_quote_version ON work_quote(work_version_id);
