-- 已有数据库显式执行；与 schema.sql 保持一致，不重建内容表。
CREATE TABLE IF NOT EXISTS work_life_context (
    work_id TEXT PRIMARY KEY REFERENCES work(id),
    person_id TEXT NOT NULL REFERENCES person(id),
    stage_label TEXT NOT NULL, date_label TEXT NOT NULL,
    year_min INTEGER, year_max INTEGER,
    certainty TEXT NOT NULL CHECK(certainty IN ('dated','approximate','disputed','unknown')),
    summary TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn')),
    CHECK((year_min IS NULL AND year_max IS NULL) OR
          (year_min IS NOT NULL AND year_max IS NOT NULL AND year_min<=year_max)),
    CHECK(certainty NOT IN ('disputed','unknown') OR year_min IS NULL),
    CHECK(certainty NOT IN ('dated','approximate') OR year_min IS NOT NULL)
);
CREATE TABLE IF NOT EXISTS work_life_evidence (
    work_id TEXT NOT NULL REFERENCES work_life_context(work_id),
    citation_id TEXT NOT NULL REFERENCES citation(id),
    PRIMARY KEY(work_id,citation_id)
);
CREATE TABLE IF NOT EXISTS work_life_event (
    work_id TEXT NOT NULL REFERENCES work_life_context(work_id),
    event_id TEXT NOT NULL REFERENCES event(id),
    relation TEXT NOT NULL CHECK(relation IN ('composition','context')),
    note TEXT NOT NULL,
    PRIMARY KEY(work_id,event_id)
);
