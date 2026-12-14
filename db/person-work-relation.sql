-- 已有内容库只追加本表；不重建任何原表。
CREATE TABLE IF NOT EXISTS person_work_relation (
    person_id TEXT NOT NULL REFERENCES person(id),
    work_id TEXT NOT NULL REFERENCES work(id),
    relation TEXT NOT NULL CHECK(relation IN ('recorded_teaching','traditional_author','collection_editor')),
    note TEXT NOT NULL CHECK(length(note)>0),
    citation_id TEXT NOT NULL REFERENCES citation(id),
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','reviewing','published','withdrawn')),
    PRIMARY KEY(person_id,work_id,relation)
);
