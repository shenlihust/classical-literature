-- 对已有库只扩展关系种类；调用方在已确认的库和 schema 中于事务内执行。
ALTER TABLE person_work_relation DROP CONSTRAINT person_work_relation_relation_check;
ALTER TABLE person_work_relation ADD CONSTRAINT person_work_relation_relation_check
    CHECK (relation IN ('recorded_teaching','traditional_author','collection_editor'));
