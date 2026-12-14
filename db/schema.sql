-- PostgreSQL 18 完整建库 SQL。仅用于空库初始化；后续变更直接执行 SQL。
-- 所有核心外键默认限制删除；原始输入与公开查询分离。
CREATE TABLE source (
    id TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL, base_url TEXT,
    source_kind TEXT NOT NULL, access_method TEXT NOT NULL,
    usage_note TEXT NOT NULL DEFAULT '', checked_at TEXT
);
CREATE TABLE source_document (
    id TEXT PRIMARY KEY NOT NULL, source_id TEXT NOT NULL REFERENCES source(id),
    title TEXT NOT NULL, url TEXT, external_id TEXT, version TEXT,
    license_note TEXT NOT NULL DEFAULT '', rights_status TEXT NOT NULL DEFAULT 'reference_only',
    capture_kind TEXT NOT NULL, snapshot_complete INTEGER NOT NULL DEFAULT 0 CHECK(snapshot_complete IN (0,1)),
    checked_on TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}' CHECK(metadata_json IS JSON)
);
CREATE TABLE citation (
    id TEXT PRIMARY KEY NOT NULL, source_document_id TEXT NOT NULL REFERENCES source_document(id),
    locator TEXT NOT NULL CHECK(length(locator)>0), excerpt TEXT, retrieved_at TEXT NOT NULL,
    UNIQUE(source_document_id,locator)
);
CREATE TABLE historical_date (
    id TEXT PRIMARY KEY NOT NULL, original_text TEXT, calendar TEXT NOT NULL,
    year_min INTEGER, year_max INTEGER, month INTEGER, day INTEGER,
    precision TEXT NOT NULL CHECK(precision IN ('unknown','year','range','month','day')),
    certainty TEXT NOT NULL, citation_id TEXT REFERENCES citation(id), conversion_note TEXT,
    CHECK(year_min IS NULL OR year_max IS NULL OR year_min<=year_max),
    CHECK(month IS NULL OR month BETWEEN 1 AND 12),
    CHECK(day IS NULL OR (month IS NOT NULL AND day BETWEEN 1 AND 31)),
    CHECK(precision NOT IN ('unknown','year','range') OR (month IS NULL AND day IS NULL))
);
CREATE TABLE person (
    id TEXT PRIMARY KEY NOT NULL, display_name TEXT NOT NULL, name_pinyin TEXT,
    dynasty TEXT, birth_date_id TEXT REFERENCES historical_date(id), death_date_id TEXT REFERENCES historical_date(id),
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','reviewing','published','withdrawn')),
    identity_match TEXT NOT NULL, review_note TEXT, revision INTEGER NOT NULL CHECK(revision>0),
    created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text), updated_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text)
);
CREATE TABLE person_name (
    id TEXT PRIMARY KEY NOT NULL, person_id TEXT NOT NULL REFERENCES person(id), name TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('display','courtesy','art','alias')), script TEXT NOT NULL DEFAULT 'Hans',
    citation_id TEXT REFERENCES citation(id), UNIQUE(person_id,kind,name)
);
CREATE INDEX person_name_lookup ON person_name(name);
CREATE TABLE author_profile (
    person_id TEXT PRIMARY KEY NOT NULL REFERENCES person(id), biography TEXT NOT NULL,
    style_summary TEXT NOT NULL, style_method TEXT NOT NULL,
    revision INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn')),
    proofreading_json TEXT NOT NULL DEFAULT '{}' CHECK(proofreading_json IS JSON)
);
CREATE TABLE person_external_id (
    person_id TEXT NOT NULL REFERENCES person(id), source_id TEXT NOT NULL REFERENCES source(id),
    external_id TEXT NOT NULL, match_status TEXT NOT NULL, review_note TEXT,
    PRIMARY KEY(source_id,external_id)
);
CREATE TABLE person_evidence (
    person_id TEXT NOT NULL REFERENCES person(id), citation_id TEXT NOT NULL REFERENCES citation(id),
    PRIMARY KEY(person_id,citation_id)
);
CREATE TABLE person_fact_evidence (
    id TEXT PRIMARY KEY NOT NULL, person_id TEXT NOT NULL REFERENCES person(id), field_key TEXT NOT NULL,
    value_text TEXT NOT NULL, citation_id TEXT NOT NULL REFERENCES citation(id),
    stance TEXT NOT NULL CHECK(stance IN ('adopted','alternative','supports','disputes')), editor_note TEXT
);
CREATE TABLE place (
    id TEXT PRIMARY KEY NOT NULL, historical_name TEXT NOT NULL, modern_label TEXT,
    latitude REAL CHECK(latitude BETWEEN -90 AND 90), longitude REAL CHECK(longitude BETWEEN -180 AND 180),
    certainty TEXT NOT NULL
);
CREATE TABLE person_place (
    id TEXT PRIMARY KEY NOT NULL, person_id TEXT NOT NULL REFERENCES person(id), place_id TEXT NOT NULL REFERENCES place(id),
    kind TEXT NOT NULL, start_date_id TEXT REFERENCES historical_date(id), end_date_id TEXT REFERENCES historical_date(id),
    citation_id TEXT REFERENCES citation(id)
);
CREATE TABLE work (
    id TEXT PRIMARY KEY NOT NULL, display_title TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('poem','ci','prose')),
    preferred_version_id TEXT, composition_date_id TEXT REFERENCES historical_date(id),
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','reviewing','published','withdrawn')),
    revision INTEGER NOT NULL CHECK(revision>0), created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text),
    updated_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text)
);
CREATE TABLE work_authorship (
    work_id TEXT NOT NULL REFERENCES work(id), person_id TEXT NOT NULL REFERENCES person(id),
    role TEXT NOT NULL DEFAULT 'author', certainty TEXT NOT NULL, citation_id TEXT REFERENCES citation(id),
    display_order INTEGER NOT NULL CHECK(display_order>=0), PRIMARY KEY(work_id,person_id,role)
);
CREATE INDEX authorship_person ON work_authorship(person_id,work_id);
CREATE TABLE author_representative_work (
    person_id TEXT NOT NULL REFERENCES author_profile(person_id), work_id TEXT NOT NULL REFERENCES work(id),
    position INTEGER NOT NULL, PRIMARY KEY(person_id,work_id)
);
-- 人物与作品的关系独立审核；传统署名关系控制相应署名的可见性。
CREATE TABLE person_work_relation (
    person_id TEXT NOT NULL REFERENCES person(id),
    work_id TEXT NOT NULL REFERENCES work(id),
    relation TEXT NOT NULL CHECK(relation IN ('recorded_teaching','traditional_author','collection_editor')),
    note TEXT NOT NULL CHECK(length(note)>0),
    citation_id TEXT NOT NULL REFERENCES citation(id),
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','reviewing','published','withdrawn')),
    PRIMARY KEY(person_id,work_id,relation)
);
CREATE TABLE author_catalog_entry (
    id TEXT PRIMARY KEY NOT NULL,
    person_id TEXT NOT NULL REFERENCES author_profile(person_id),
    source_document_id TEXT NOT NULL REFERENCES source_document(id),
    ordinal INTEGER NOT NULL CHECK(ordinal>0),
    title TEXT NOT NULL CHECK(length(title)>0), source_title TEXT NOT NULL, section TEXT NOT NULL,
    editorial_note TEXT NOT NULL DEFAULT '', work_id TEXT REFERENCES work(id),
    text_state TEXT NOT NULL CHECK(text_state IN ('awaiting_user_text','available','attribution_pending')),
    status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn')),
    UNIQUE(person_id,source_document_id,ordinal)
);
CREATE TABLE work_version (
    id TEXT PRIMARY KEY NOT NULL, work_id TEXT NOT NULL REFERENCES work(id), version_label TEXT NOT NULL,
    source_document_id TEXT NOT NULL REFERENCES source_document(id),
    display_text TEXT NOT NULL CHECK(length(display_text)>0), script TEXT NOT NULL CHECK(script='Hans'),
    transform_note TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>0),
    status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn')),
    review_status TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text),
    UNIQUE(work_id,id), UNIQUE(work_id,revision)
);
CREATE TABLE work_review (
    work_version_id TEXT PRIMARY KEY NOT NULL REFERENCES work_version(id),
    status TEXT NOT NULL, reviewer_kind TEXT NOT NULL CHECK(reviewer_kind IN ('ai','human')),
    reviewed_on TEXT, reviewer_name TEXT, scope_json TEXT NOT NULL CHECK(scope_json IS JSON),
    notes_json TEXT NOT NULL CHECK(notes_json IS JSON), publication_status TEXT NOT NULL,
    CHECK(reviewer_kind!='human' OR reviewer_name IS NOT NULL)
);
CREATE TABLE work_version_source (
    work_version_id TEXT NOT NULL REFERENCES work_version(id), source_document_id TEXT NOT NULL REFERENCES source_document(id),
    role TEXT NOT NULL CHECK(role IN ('primary','supporting','proofreading')), citation_id TEXT NOT NULL REFERENCES citation(id),
    editorial_note TEXT, PRIMARY KEY(work_version_id,source_document_id,role)
);
CREATE TABLE source_text (
    source_document_id TEXT PRIMARY KEY NOT NULL REFERENCES source_document(id),
    original_text TEXT NOT NULL, script TEXT NOT NULL, capture_method TEXT NOT NULL,
    source_html_sha256 TEXT CHECK(source_html_sha256 IS NULL OR length(source_html_sha256)=64),
    metadata_json TEXT NOT NULL CHECK(metadata_json IS JSON),
    access_scope TEXT NOT NULL CHECK(access_scope='backstage_only')
);
CREATE TABLE segment (
    id TEXT PRIMARY KEY NOT NULL, work_version_id TEXT NOT NULL REFERENCES work_version(id),
    parent_segment_id TEXT, kind TEXT NOT NULL, ordinal INTEGER NOT NULL CHECK(ordinal>=0),
    text TEXT NOT NULL CHECK(length(text)>0),
    UNIQUE(id,work_version_id),
    FOREIGN KEY(parent_segment_id,work_version_id) REFERENCES segment(id,work_version_id),
    CHECK(parent_segment_id IS NULL OR parent_segment_id!=id),
    CHECK(kind!='title' OR parent_segment_id IS NULL)
);
CREATE UNIQUE INDEX segment_order ON segment(work_version_id,coalesce(parent_segment_id,''),ordinal);
CREATE UNIQUE INDEX one_title ON segment(work_version_id) WHERE kind='title';
CREATE INDEX segment_parent ON segment(parent_segment_id,ordinal);
CREATE TABLE pronunciation (
    id TEXT PRIMARY KEY NOT NULL, segment_id TEXT NOT NULL REFERENCES segment(id),
    start_offset INTEGER NOT NULL CHECK(start_offset>=0), end_offset INTEGER NOT NULL,
    character TEXT NOT NULL CHECK(length(character)=1), reading TEXT NOT NULL CHECK(length(reading)>0),
    scheme TEXT NOT NULL, method TEXT NOT NULL, note TEXT,
    status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn')),
    CHECK(end_offset=start_offset+1), UNIQUE(segment_id,start_offset)
);
CREATE TABLE teaching_content (
    id TEXT PRIMARY KEY NOT NULL, work_version_id TEXT NOT NULL REFERENCES work_version(id),
    kind TEXT NOT NULL CHECK(kind IN ('translation','annotation','guide','appreciation','background')),
    term TEXT, content TEXT NOT NULL CHECK(length(content)>0), method TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>0), status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn')),
    UNIQUE(id,work_version_id)
);
CREATE TABLE teaching_anchor (
    teaching_content_id TEXT NOT NULL, segment_id TEXT NOT NULL, work_version_id TEXT NOT NULL,
    start_offset INTEGER NOT NULL CHECK(start_offset>=0), end_offset INTEGER NOT NULL,
    sequence INTEGER NOT NULL CHECK(sequence>=0), CHECK(end_offset>start_offset),
    PRIMARY KEY(teaching_content_id,sequence),
    FOREIGN KEY(teaching_content_id,work_version_id) REFERENCES teaching_content(id,work_version_id),
    FOREIGN KEY(segment_id,work_version_id) REFERENCES segment(id,work_version_id)
);
CREATE INDEX anchor_segment ON teaching_anchor(segment_id);
CREATE TABLE teaching_evidence (
    teaching_content_id TEXT NOT NULL REFERENCES teaching_content(id), citation_id TEXT NOT NULL REFERENCES citation(id),
    note TEXT, PRIMARY KEY(teaching_content_id,citation_id)
);
CREATE TABLE text_revision_mapping (
    old_segment_id TEXT NOT NULL REFERENCES segment(id), new_segment_id TEXT REFERENCES segment(id),
    mapping_status TEXT NOT NULL, review_note TEXT, PRIMARY KEY(old_segment_id,new_segment_id)
);
CREATE TABLE taxonomy_term (
    id TEXT PRIMARY KEY NOT NULL, dimension TEXT NOT NULL, name TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '', parent_id TEXT REFERENCES taxonomy_term(id),
    applicable_kinds TEXT NOT NULL, definition TEXT, UNIQUE(dimension,name)
);
CREATE TABLE work_term (
    work_id TEXT NOT NULL REFERENCES work(id), term_id TEXT NOT NULL REFERENCES taxonomy_term(id),
    origin TEXT NOT NULL, citation_id TEXT REFERENCES citation(id), review_status TEXT NOT NULL,
    PRIMARY KEY(work_id,term_id)
);
CREATE INDEX work_term_lookup ON work_term(term_id,work_id);
CREATE TABLE tune_pattern (
    id TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL UNIQUE, aliases TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL
);
CREATE TABLE work_tune (
    work_id TEXT NOT NULL REFERENCES work(id), tune_pattern_id TEXT NOT NULL REFERENCES tune_pattern(id),
    citation_id TEXT REFERENCES citation(id), PRIMARY KEY(work_id,tune_pattern_id)
);
CREATE TABLE collection (
    id TEXT PRIMARY KEY NOT NULL, title TEXT NOT NULL, kind TEXT NOT NULL, description TEXT,
    source_document_id TEXT REFERENCES source_document(id)
);
CREATE TABLE collection_entry (
    id TEXT PRIMARY KEY NOT NULL, collection_id TEXT NOT NULL REFERENCES collection(id), work_id TEXT NOT NULL REFERENCES work(id),
    work_version_id TEXT, parent_entry_id TEXT REFERENCES collection_entry(id), position INTEGER NOT NULL,
    FOREIGN KEY(work_id,work_version_id) REFERENCES work_version(work_id,id)
);
CREATE TABLE editorial_article (
    id TEXT PRIMARY KEY NOT NULL, title TEXT NOT NULL, summary TEXT, revision INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn'))
);
CREATE TABLE article_block (
    id TEXT PRIMARY KEY NOT NULL, article_id TEXT NOT NULL REFERENCES editorial_article(id),
    revision INTEGER NOT NULL, kind TEXT NOT NULL, position INTEGER NOT NULL, text TEXT NOT NULL,
    UNIQUE(id,article_id,revision)
);
CREATE TABLE article_work (
    article_id TEXT NOT NULL REFERENCES editorial_article(id), work_id TEXT NOT NULL REFERENCES work(id),
    position INTEGER NOT NULL, note TEXT, PRIMARY KEY(article_id,work_id)
);
CREATE TABLE article_person (
    article_id TEXT NOT NULL REFERENCES editorial_article(id), person_id TEXT NOT NULL REFERENCES person(id),
    position INTEGER NOT NULL, note TEXT, PRIMARY KEY(article_id,person_id)
);
CREATE TABLE event (
    id TEXT PRIMARY KEY NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL, description TEXT,
    start_date_id TEXT NOT NULL REFERENCES historical_date(id), end_date_id TEXT REFERENCES historical_date(id),
    time_semantics TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn'))
);
CREATE TABLE event_person (
    event_id TEXT NOT NULL REFERENCES event(id), person_id TEXT NOT NULL REFERENCES person(id),
    role TEXT NOT NULL DEFAULT 'participant', PRIMARY KEY(event_id,person_id)
);
CREATE INDEX event_person_lookup ON event_person(person_id,event_id);
CREATE TABLE event_place (
    event_id TEXT NOT NULL REFERENCES event(id), place_id TEXT NOT NULL REFERENCES place(id),
    certainty TEXT NOT NULL, PRIMARY KEY(event_id,place_id)
);
CREATE TABLE event_work (
    event_id TEXT NOT NULL REFERENCES event(id), work_id TEXT NOT NULL REFERENCES work(id),
    certainty TEXT NOT NULL, PRIMARY KEY(event_id,work_id)
);
CREATE TABLE event_evidence (
    event_id TEXT NOT NULL REFERENCES event(id), citation_id TEXT NOT NULL REFERENCES citation(id),
    stance TEXT NOT NULL, note TEXT, PRIMARY KEY(event_id,citation_id)
);
CREATE TABLE relation_type (
    id TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL, directed INTEGER NOT NULL CHECK(directed IN (0,1)),
    inverse_label TEXT, category TEXT NOT NULL, UNIQUE(id,directed)
);
CREATE TABLE person_relation (
    id TEXT PRIMARY KEY NOT NULL, from_person_id TEXT NOT NULL REFERENCES person(id),
    to_person_id TEXT NOT NULL REFERENCES person(id), type_id TEXT NOT NULL, directed INTEGER NOT NULL,
    start_date_id TEXT REFERENCES historical_date(id), end_date_id TEXT REFERENCES historical_date(id),
    time_semantics TEXT NOT NULL, certainty TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn')),
    FOREIGN KEY(type_id,directed) REFERENCES relation_type(id,directed),
    CHECK(from_person_id!=to_person_id), CHECK(directed=1 OR from_person_id<to_person_id)
);
CREATE UNIQUE INDEX relation_identity ON person_relation(
    from_person_id,to_person_id,type_id,coalesce(start_date_id,''),coalesce(end_date_id,'')
);
CREATE INDEX relation_target ON person_relation(to_person_id,type_id);
CREATE TABLE relation_evidence (
    relation_id TEXT NOT NULL REFERENCES person_relation(id), citation_id TEXT NOT NULL REFERENCES citation(id),
    stance TEXT NOT NULL, quoted_locator TEXT NOT NULL, note TEXT, PRIMARY KEY(relation_id,citation_id)
);
CREATE TABLE media_generation (
    id TEXT PRIMARY KEY NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL, generated_at TEXT,
    prompt_record TEXT, parameters TEXT NOT NULL DEFAULT '{}' CHECK(parameters IS JSON), review_note TEXT
);
CREATE TABLE media_asset (
    id TEXT PRIMARY KEY NOT NULL, media_type TEXT NOT NULL, title TEXT NOT NULL,
    origin_kind TEXT NOT NULL CHECK(origin_kind IN ('original','licensed','public_domain','ai_generated','ai_edited','unknown')),
    creator_credit TEXT, source_document_id TEXT REFERENCES source_document(id),
    rights_status TEXT NOT NULL, license_name TEXT, license_url TEXT, attribution_text TEXT,
    generation_id TEXT REFERENCES media_generation(id), review_status TEXT NOT NULL,
    lifecycle_status TEXT NOT NULL CHECK(lifecycle_status IN ('placeholder','active','withdrawn'))
);
CREATE TABLE media_file (
    id TEXT PRIMARY KEY NOT NULL, asset_id TEXT NOT NULL REFERENCES media_asset(id),
    variant_key TEXT NOT NULL, storage_key TEXT, mime_type TEXT, width INTEGER CHECK(width>0),
    height INTEGER CHECK(height>0), byte_size INTEGER CHECK(byte_size>=0),
    sha256 TEXT CHECK(sha256 IS NULL OR length(sha256)=64), parent_file_id TEXT,
    transform_spec TEXT NOT NULL DEFAULT '{}' CHECK(transform_spec IS JSON),
    status TEXT NOT NULL CHECK(status IN ('planned','ready','withdrawn')),
    UNIQUE(id,asset_id), UNIQUE(asset_id,variant_key),
    FOREIGN KEY(parent_file_id,asset_id) REFERENCES media_file(id,asset_id),
    CHECK(parent_file_id IS NULL OR parent_file_id!=id),
    CHECK(status!='ready' OR (storage_key IS NOT NULL AND sha256 IS NOT NULL))
);
CREATE INDEX media_file_hash ON media_file(sha256);
CREATE TABLE media_generation_input (
    generation_id TEXT NOT NULL REFERENCES media_generation(id), input_asset_id TEXT NOT NULL REFERENCES media_asset(id),
    input_file_id TEXT, role TEXT NOT NULL,
    FOREIGN KEY(input_file_id,input_asset_id) REFERENCES media_file(id,asset_id),
    PRIMARY KEY(generation_id,input_asset_id,role)
);

CREATE TABLE work_media (
    id TEXT PRIMARY KEY NOT NULL, work_id TEXT NOT NULL REFERENCES work(id),
    work_version_id TEXT, segment_id TEXT, asset_id TEXT NOT NULL REFERENCES media_asset(id),
    role TEXT NOT NULL, position INTEGER NOT NULL CHECK(position>=0), caption TEXT NOT NULL, alt_text TEXT NOT NULL,
    credit_override TEXT, focal_x REAL NOT NULL DEFAULT 0.5 CHECK(focal_x BETWEEN 0 AND 1),
    focal_y REAL NOT NULL DEFAULT 0.5 CHECK(focal_y BETWEEN 0 AND 1), preferred_file_id TEXT,
    status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn','needs_review')),
    FOREIGN KEY(preferred_file_id,asset_id) REFERENCES media_file(id,asset_id),
    FOREIGN KEY(work_id,work_version_id) REFERENCES work_version(work_id,id),
    FOREIGN KEY(segment_id,work_version_id) REFERENCES segment(id,work_version_id),
    CHECK(segment_id IS NULL OR work_version_id IS NOT NULL)
);
CREATE TABLE person_media (
    id TEXT PRIMARY KEY NOT NULL, person_id TEXT NOT NULL REFERENCES person(id),
    date_description TEXT, asset_id TEXT NOT NULL REFERENCES media_asset(id),
    role TEXT NOT NULL, position INTEGER NOT NULL CHECK(position>=0), caption TEXT NOT NULL, alt_text TEXT NOT NULL,
    credit_override TEXT, focal_x REAL NOT NULL DEFAULT 0.5 CHECK(focal_x BETWEEN 0 AND 1),
    focal_y REAL NOT NULL DEFAULT 0.5 CHECK(focal_y BETWEEN 0 AND 1), preferred_file_id TEXT,
    status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn','needs_review')),
    FOREIGN KEY(preferred_file_id,asset_id) REFERENCES media_file(id,asset_id)
);
CREATE TABLE article_media (
    id TEXT PRIMARY KEY NOT NULL, article_id TEXT NOT NULL REFERENCES editorial_article(id),
    article_block_id TEXT, article_revision INTEGER, asset_id TEXT NOT NULL REFERENCES media_asset(id),
    role TEXT NOT NULL, position INTEGER NOT NULL CHECK(position>=0), caption TEXT NOT NULL, alt_text TEXT NOT NULL,
    credit_override TEXT, focal_x REAL NOT NULL DEFAULT 0.5 CHECK(focal_x BETWEEN 0 AND 1),
    focal_y REAL NOT NULL DEFAULT 0.5 CHECK(focal_y BETWEEN 0 AND 1), preferred_file_id TEXT,
    status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn','needs_review')),
    FOREIGN KEY(preferred_file_id,asset_id) REFERENCES media_file(id,asset_id),
    FOREIGN KEY(article_block_id,article_id,article_revision) REFERENCES article_block(id,article_id,revision),
    CHECK(article_block_id IS NULL OR article_revision IS NOT NULL)
);
CREATE UNIQUE INDEX one_work_cover ON work_media(work_id) WHERE role='cover' AND status='published';
CREATE UNIQUE INDEX one_person_portrait ON person_media(person_id) WHERE role='portrait_primary' AND status='published';
CREATE UNIQUE INDEX one_article_cover ON article_media(article_id) WHERE role='cover' AND status='published';
CREATE INDEX work_media_asset ON work_media(asset_id);
CREATE INDEX person_media_asset ON person_media(asset_id);
CREATE INDEX article_media_asset ON article_media(asset_id);

CREATE TABLE import_batch (
    id TEXT PRIMARY KEY NOT NULL, source_id TEXT NOT NULL REFERENCES source(id),
    source_revision TEXT NOT NULL, started_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text), finished_at TEXT,
    status TEXT NOT NULL CHECK(status IN ('running','applied','reused','candidate','failed')),
    summary TEXT NOT NULL DEFAULT '{}' CHECK(summary IS JSON), error TEXT
);
CREATE TABLE source_record (
    id TEXT PRIMARY KEY NOT NULL, batch_id TEXT NOT NULL REFERENCES import_batch(id),
    source_id TEXT NOT NULL REFERENCES source(id), source_document_id TEXT REFERENCES source_document(id),
    source_revision TEXT NOT NULL, record_key TEXT NOT NULL, payload TEXT NOT NULL,
    sha256 TEXT NOT NULL CHECK(length(sha256)=64), byte_size INTEGER NOT NULL CHECK(byte_size>=0),
    parse_status TEXT NOT NULL CHECK(parse_status IN ('pending','valid','failed')),
    error TEXT, UNIQUE(source_id,source_revision,record_key,sha256)
);
CREATE TABLE import_batch_record (
    batch_id TEXT NOT NULL REFERENCES import_batch(id), source_record_id TEXT NOT NULL REFERENCES source_record(id),
    action TEXT NOT NULL CHECK(action IN ('captured','reused')), PRIMARY KEY(batch_id,source_record_id)
);
CREATE TABLE imported_package (
    source_id TEXT PRIMARY KEY NOT NULL REFERENCES source(id), applied_batch_id TEXT NOT NULL REFERENCES import_batch(id),
    fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64), imported_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text)
);
CREATE TABLE work_source_mapping (
    source_record_id TEXT NOT NULL REFERENCES source_record(id), work_id TEXT NOT NULL REFERENCES work(id),
    work_version_id TEXT NOT NULL REFERENCES work_version(id), mapping_status TEXT NOT NULL,
    PRIMARY KEY(source_record_id,work_id)
);
CREATE TABLE person_source_mapping (
    source_record_id TEXT NOT NULL REFERENCES source_record(id), person_id TEXT NOT NULL REFERENCES person(id),
    mapping_status TEXT NOT NULL, PRIMARY KEY(source_record_id,person_id)
);
CREATE TABLE revision_candidate (
    id TEXT PRIMARY KEY NOT NULL, batch_id TEXT NOT NULL REFERENCES import_batch(id),
    source_record_id TEXT NOT NULL REFERENCES source_record(id), record_key TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','accepted','rejected')),
    reason TEXT NOT NULL, UNIQUE(batch_id,source_record_id)
);
CREATE TABLE revision_log (
    id TEXT PRIMARY KEY NOT NULL, entity_table TEXT NOT NULL, entity_id TEXT NOT NULL,
    revision INTEGER NOT NULL, action TEXT NOT NULL, actor TEXT NOT NULL,
    reason TEXT NOT NULL, timestamp TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text)
);

CREATE FUNCTION guard_source_record_payload_immutable() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    RAISE EXCEPTION USING MESSAGE='raw source records are immutable', ERRCODE='23514';
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER source_record_payload_immutable BEFORE UPDATE OF source_id,source_revision,record_key,payload,sha256,byte_size ON source_record
FOR EACH ROW EXECUTE FUNCTION guard_source_record_payload_immutable();
CREATE FUNCTION guard_source_record_no_delete() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    RAISE EXCEPTION USING MESSAGE='raw source records cannot be deleted', ERRCODE='23514';
    RETURN OLD;
END;
$guard$;
CREATE TRIGGER source_record_no_delete BEFORE DELETE ON source_record
FOR EACH ROW EXECUTE FUNCTION guard_source_record_no_delete();
CREATE FUNCTION guard_work_version_text_immutable() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    RAISE EXCEPTION USING MESSAGE='create a new text version instead', ERRCODE='23514';
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER work_version_text_immutable BEFORE UPDATE OF work_id,display_text,script,revision ON work_version
FOR EACH ROW EXECUTE FUNCTION guard_work_version_text_immutable();
CREATE FUNCTION guard_segment_text_immutable() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    RAISE EXCEPTION USING MESSAGE='create new version segments instead', ERRCODE='23514';
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER segment_text_immutable BEFORE UPDATE OF work_version_id,parent_segment_id,kind,ordinal,text ON segment
FOR EACH ROW EXECUTE FUNCTION guard_segment_text_immutable();
CREATE FUNCTION guard_pronunciation_bounds() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.end_offset>(SELECT length(text) FROM segment WHERE id=NEW.segment_id)
 OR NEW.character!=(SELECT substr(text,NEW.start_offset+1,1) FROM segment WHERE id=NEW.segment_id) THEN
    RAISE EXCEPTION USING MESSAGE='pronunciation codepoint mismatch', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER pronunciation_bounds BEFORE INSERT ON pronunciation
FOR EACH ROW EXECUTE FUNCTION guard_pronunciation_bounds();
CREATE FUNCTION guard_pronunciation_update_bounds() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.end_offset>(SELECT length(text) FROM segment WHERE id=NEW.segment_id)
 OR NEW.character!=(SELECT substr(text,NEW.start_offset+1,1) FROM segment WHERE id=NEW.segment_id) THEN
    RAISE EXCEPTION USING MESSAGE='pronunciation codepoint mismatch', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER pronunciation_update_bounds BEFORE UPDATE ON pronunciation
FOR EACH ROW EXECUTE FUNCTION guard_pronunciation_update_bounds();
CREATE FUNCTION guard_teaching_anchor_bounds() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.end_offset>(SELECT length(text) FROM segment WHERE id=NEW.segment_id)
 OR ((SELECT kind FROM teaching_content WHERE id=NEW.teaching_content_id)='annotation'
 AND (SELECT term FROM teaching_content WHERE id=NEW.teaching_content_id)!=
 (SELECT substr(text,NEW.start_offset+1,NEW.end_offset-NEW.start_offset) FROM segment WHERE id=NEW.segment_id)) THEN
    RAISE EXCEPTION USING MESSAGE='teaching anchor mismatch', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER teaching_anchor_bounds BEFORE INSERT ON teaching_anchor
FOR EACH ROW EXECUTE FUNCTION guard_teaching_anchor_bounds();
CREATE FUNCTION guard_teaching_anchor_update_bounds() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.end_offset>(SELECT length(text) FROM segment WHERE id=NEW.segment_id)
 OR ((SELECT kind FROM teaching_content WHERE id=NEW.teaching_content_id)='annotation'
 AND (SELECT term FROM teaching_content WHERE id=NEW.teaching_content_id)!=
 (SELECT substr(text,NEW.start_offset+1,NEW.end_offset-NEW.start_offset) FROM segment WHERE id=NEW.segment_id)) THEN
    RAISE EXCEPTION USING MESSAGE='teaching anchor mismatch', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER teaching_anchor_update_bounds BEFORE UPDATE ON teaching_anchor
FOR EACH ROW EXECUTE FUNCTION guard_teaching_anchor_update_bounds();

CREATE FUNCTION guard_published_work_guard() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.status='published' AND NOT EXISTS (
 SELECT 1 FROM work_version v JOIN work_review r ON r.work_version_id=v.id
 WHERE v.id=NEW.preferred_version_id AND v.work_id=NEW.id AND v.status='published'
 AND r.reviewer_kind='human' AND r.status='approved' AND r.reviewer_name IS NOT NULL
) THEN
    RAISE EXCEPTION USING MESSAGE='published work requires human-approved version', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER published_work_guard BEFORE UPDATE OF status,preferred_version_id ON work
FOR EACH ROW EXECUTE FUNCTION guard_published_work_guard();
CREATE FUNCTION guard_published_work_insert_guard() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.status='published' THEN
    RAISE EXCEPTION USING MESSAGE='insert draft and review before publication', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER published_work_insert_guard BEFORE INSERT ON work
FOR EACH ROW EXECUTE FUNCTION guard_published_work_insert_guard();

CREATE INDEX work_media_order ON work_media(work_id,role,position);
CREATE FUNCTION guard_work_media_insert_published() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.status='published' AND (
 length(trim(NEW.caption))=0 OR length(trim(NEW.alt_text))=0 OR NOT EXISTS (
 SELECT 1 FROM media_asset a JOIN media_file f ON f.asset_id=a.id
 WHERE a.id=NEW.asset_id AND a.lifecycle_status='active' AND a.review_status='approved'
 AND a.rights_status IN ('public_domain','licensed','owned') AND a.source_document_id IS NOT NULL
 AND f.id=NEW.preferred_file_id AND f.status='ready'
)) THEN
    RAISE EXCEPTION USING MESSAGE='published media requires approved asset and ready file', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER work_media_insert_published BEFORE INSERT ON work_media
FOR EACH ROW EXECUTE FUNCTION guard_work_media_insert_published();
CREATE FUNCTION guard_work_media_update_published() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.status='published' AND (
 length(trim(NEW.caption))=0 OR length(trim(NEW.alt_text))=0 OR NOT EXISTS (
 SELECT 1 FROM media_asset a JOIN media_file f ON f.asset_id=a.id
 WHERE a.id=NEW.asset_id AND a.lifecycle_status='active' AND a.review_status='approved'
 AND a.rights_status IN ('public_domain','licensed','owned') AND a.source_document_id IS NOT NULL
 AND f.id=NEW.preferred_file_id AND f.status='ready'
)) THEN
    RAISE EXCEPTION USING MESSAGE='published media requires approved asset and ready file', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER work_media_update_published BEFORE UPDATE ON work_media
FOR EACH ROW EXECUTE FUNCTION guard_work_media_update_published();

CREATE INDEX person_media_order ON person_media(person_id,role,position);
CREATE FUNCTION guard_person_media_insert_published() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.status='published' AND (
 length(trim(NEW.caption))=0 OR length(trim(NEW.alt_text))=0 OR NOT EXISTS (
 SELECT 1 FROM media_asset a JOIN media_file f ON f.asset_id=a.id
 WHERE a.id=NEW.asset_id AND a.lifecycle_status='active' AND a.review_status='approved'
 AND a.rights_status IN ('public_domain','licensed','owned') AND a.source_document_id IS NOT NULL
 AND f.id=NEW.preferred_file_id AND f.status='ready'
)) THEN
    RAISE EXCEPTION USING MESSAGE='published media requires approved asset and ready file', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER person_media_insert_published BEFORE INSERT ON person_media
FOR EACH ROW EXECUTE FUNCTION guard_person_media_insert_published();
CREATE FUNCTION guard_person_media_update_published() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.status='published' AND (
 length(trim(NEW.caption))=0 OR length(trim(NEW.alt_text))=0 OR NOT EXISTS (
 SELECT 1 FROM media_asset a JOIN media_file f ON f.asset_id=a.id
 WHERE a.id=NEW.asset_id AND a.lifecycle_status='active' AND a.review_status='approved'
 AND a.rights_status IN ('public_domain','licensed','owned') AND a.source_document_id IS NOT NULL
 AND f.id=NEW.preferred_file_id AND f.status='ready'
)) THEN
    RAISE EXCEPTION USING MESSAGE='published media requires approved asset and ready file', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER person_media_update_published BEFORE UPDATE ON person_media
FOR EACH ROW EXECUTE FUNCTION guard_person_media_update_published();

CREATE INDEX article_media_order ON article_media(article_id,role,position);
CREATE FUNCTION guard_article_media_insert_published() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.status='published' AND (
 length(trim(NEW.caption))=0 OR length(trim(NEW.alt_text))=0 OR NOT EXISTS (
 SELECT 1 FROM media_asset a JOIN media_file f ON f.asset_id=a.id
 WHERE a.id=NEW.asset_id AND a.lifecycle_status='active' AND a.review_status='approved'
 AND a.rights_status IN ('public_domain','licensed','owned') AND a.source_document_id IS NOT NULL
 AND f.id=NEW.preferred_file_id AND f.status='ready'
)) THEN
    RAISE EXCEPTION USING MESSAGE='published media requires approved asset and ready file', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER article_media_insert_published BEFORE INSERT ON article_media
FOR EACH ROW EXECUTE FUNCTION guard_article_media_insert_published();
CREATE FUNCTION guard_article_media_update_published() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.status='published' AND (
 length(trim(NEW.caption))=0 OR length(trim(NEW.alt_text))=0 OR NOT EXISTS (
 SELECT 1 FROM media_asset a JOIN media_file f ON f.asset_id=a.id
 WHERE a.id=NEW.asset_id AND a.lifecycle_status='active' AND a.review_status='approved'
 AND a.rights_status IN ('public_domain','licensed','owned') AND a.source_document_id IS NOT NULL
 AND f.id=NEW.preferred_file_id AND f.status='ready'
)) THEN
    RAISE EXCEPTION USING MESSAGE='published media requires approved asset and ready file', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE TRIGGER article_media_update_published BEFORE UPDATE ON article_media
FOR EACH ROW EXECUTE FUNCTION guard_article_media_update_published();

ALTER TABLE work ADD CONSTRAINT work_preferred_version_fk FOREIGN KEY(id,preferred_version_id) REFERENCES work_version(work_id,id) DEFERRABLE INITIALLY DEFERRED;

CREATE TABLE work_life_context (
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
CREATE TABLE work_life_evidence (
    work_id TEXT NOT NULL REFERENCES work_life_context(work_id),
    citation_id TEXT NOT NULL REFERENCES citation(id),
    PRIMARY KEY(work_id,citation_id)
);
CREATE TABLE work_life_event (
    work_id TEXT NOT NULL REFERENCES work_life_context(work_id),
    event_id TEXT NOT NULL REFERENCES event(id),
    relation TEXT NOT NULL CHECK(relation IN ('composition','context')),
    note TEXT NOT NULL,
    PRIMARY KEY(work_id,event_id)
);

CREATE TABLE journey_site (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL, modern_label TEXT NOT NULL,
    longitude DOUBLE PRECISION NOT NULL CHECK(longitude BETWEEN -180 AND 180),
    latitude DOUBLE PRECISION NOT NULL CHECK(latitude BETWEEN -90 AND 90),
    location_note TEXT NOT NULL, source_url TEXT NOT NULL
);
CREATE TABLE journey_stop (
    person_id TEXT NOT NULL REFERENCES person(id),
    sequence INTEGER NOT NULL CHECK(sequence>0),
    site_id TEXT NOT NULL REFERENCES journey_site(id),
    event_id TEXT REFERENCES event(id),
    work_id TEXT REFERENCES work_life_context(work_id),
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','reviewing','published','withdrawn')),
    PRIMARY KEY(person_id,sequence),
    CHECK((event_id IS NULL) <> (work_id IS NULL))
);

CREATE TABLE work_quote (
    id TEXT PRIMARY KEY,
    work_version_id TEXT NOT NULL REFERENCES work_version(id),
    text TEXT NOT NULL CHECK(length(text)>0),
    selection_note TEXT NOT NULL CHECK(length(selection_note)>0),
    status TEXT NOT NULL CHECK(status IN ('draft','reviewing','published','withdrawn')),
    UNIQUE(id,work_version_id)
);
CREATE TABLE work_quote_anchor (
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
CREATE INDEX work_quote_version ON work_quote(work_version_id);

-- BEGIN ACCOUNT SCHEMA
CREATE TABLE app_user (
    id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user','admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE user_identity (
    provider TEXT NOT NULL, subject TEXT NOT NULL,
    user_id TEXT NOT NULL REFERENCES app_user(id), login TEXT NOT NULL,
    PRIMARY KEY(provider,subject), UNIQUE(user_id,provider)
);
CREATE TABLE user_session (
    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES app_user(id),
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX user_session_expiry ON user_session(expires_at);
CREATE TABLE oauth_attempt (
    state_hash TEXT PRIMARY KEY, browser_hash TEXT NOT NULL,
    verifier TEXT NOT NULL, return_to TEXT NOT NULL, expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX oauth_attempt_expiry ON oauth_attempt(expires_at);
CREATE TABLE favorite_work (
    user_id TEXT NOT NULL REFERENCES app_user(id), work_id TEXT NOT NULL REFERENCES work(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(user_id,work_id)
);
CREATE TABLE favorite_author (
    user_id TEXT NOT NULL REFERENCES app_user(id),
    person_id TEXT NOT NULL REFERENCES author_profile(person_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(user_id,person_id)
);
CREATE TABLE account_audit (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES app_user(id), action TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- END ACCOUNT SCHEMA

-- BEGIN DEVELOPMENT CONTENT POLICY
-- 单人开发默认直接展示内容；审核记录仍保持真实，不伪造人工终审。
CREATE TABLE content_settings (
    id INTEGER PRIMARY KEY CHECK(id=1),
    auto_publish BOOLEAN NOT NULL DEFAULT TRUE
);
INSERT INTO content_settings(id,auto_publish) VALUES (1,TRUE);

CREATE OR REPLACE FUNCTION guard_published_work_guard() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.status='published' AND NOT (SELECT auto_publish FROM content_settings WHERE id=1) AND NOT EXISTS (
        SELECT 1 FROM work_version v JOIN work_review r ON r.work_version_id=v.id
        WHERE v.id=NEW.preferred_version_id AND v.work_id=NEW.id AND v.status='published'
          AND r.reviewer_kind='human' AND r.status='approved' AND r.reviewer_name IS NOT NULL
    ) THEN
        RAISE EXCEPTION USING MESSAGE='published work requires human-approved version', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;
CREATE OR REPLACE FUNCTION guard_published_work_insert_guard() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    IF NEW.status='published' AND NOT (SELECT auto_publish FROM content_settings WHERE id=1) THEN
        RAISE EXCEPTION USING MESSAGE='insert draft and review before publication', ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$guard$;

CREATE FUNCTION auto_publish_content() RETURNS trigger LANGUAGE plpgsql AS $policy$
BEGIN
    IF NEW.status IN ('draft','reviewing') AND (SELECT auto_publish FROM content_settings WHERE id=1) THEN
        NEW.status := 'published';
    END IF;
    RETURN NEW;
END;
$policy$;
DO $policy$
DECLARE table_name TEXT;
BEGIN
    FOREACH table_name IN ARRAY ARRAY[
        'person','author_profile','work','work_version','event','person_relation',
        'person_work_relation','author_catalog_entry','pronunciation','teaching_content',
        'journey_stop','work_life_context','work_quote','editorial_article'
    ] LOOP
        EXECUTE 'CREATE TRIGGER a_auto_publish_content BEFORE INSERT OR UPDATE OF status ON '
            || quote_ident(table_name) || ' FOR EACH ROW EXECUTE FUNCTION auto_publish_content()';
    END LOOP;
END;
$policy$;
-- END DEVELOPMENT CONTENT POLICY

-- 教材收录关联：同一作品可进入多个教材及册次，选段偏移按 Unicode 码点计。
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
