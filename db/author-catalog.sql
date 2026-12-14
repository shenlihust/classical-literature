-- 仅新增目录元数据；不将缺少正文的篇目伪装成可阅读作品。
CREATE TABLE IF NOT EXISTS author_catalog_entry (
    id TEXT PRIMARY KEY NOT NULL,
    person_id TEXT NOT NULL REFERENCES author_profile(person_id),
    source_document_id TEXT NOT NULL REFERENCES source_document(id),
    ordinal INTEGER NOT NULL CHECK(ordinal>0),
    title TEXT NOT NULL CHECK(length(title)>0),
    source_title TEXT NOT NULL,
    section TEXT NOT NULL,
    editorial_note TEXT NOT NULL DEFAULT '',
    work_id TEXT REFERENCES work(id),
    text_state TEXT NOT NULL CHECK(text_state IN ('awaiting_user_text','available','attribution_pending')),
    status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn')),
    UNIQUE(person_id,source_document_id,ordinal)
);
