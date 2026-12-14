import pytest
from sqlalchemy.exc import IntegrityError

from classical_literature.db import connect
from classical_literature.repository import Catalog


def media(db, suffix):
    db.execute("""INSERT INTO media_asset
        (id,media_type,title,origin_kind,source_document_id,rights_status,review_status,lifecycle_status)
        VALUES (?, 'image','测试素材','public_domain','S01','public_domain','approved','active')""",
        ("A" + suffix,))
    db.execute("""INSERT INTO media_file
        (id,asset_id,variant_key,storage_key,sha256,status)
        VALUES (?,?,'original',? ,?,'ready')""", ("F" + suffix, "A" + suffix, suffix + ".png", "a" * 64))


def cover(db, identity, suffix):
    db.execute("""INSERT INTO work_media
        (id,work_id,asset_id,role,position,caption,alt_text,preferred_file_id,status)
        VALUES (?,'W08',?,'cover',0,'测试图注','测试替代文本',?,'published')""",
        (identity, "A" + suffix, "F" + suffix))


def test_foreign_keys_and_preferred_version_ownership(loaded_db):
    with connect(loaded_db) as db:
        with pytest.raises(IntegrityError), db.connection.begin_nested():
            db.execute("UPDATE work_authorship SET person_id='missing' WHERE work_id='W08'")
        db.rollback()
        # 循环外键延迟到事务提交检查，不能把其他作品版本设为首选。
        db.execute("UPDATE work SET preferred_version_id='W09-v1' WHERE id='W08'")
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_immutable_text_and_cross_version_parent(loaded_db):
    with connect(loaded_db) as db:
        with pytest.raises(IntegrityError, match="new text version"), db.connection.begin_nested():
            db.execute("UPDATE work_version SET display_text='覆盖' WHERE id='W08-v1'")
        with pytest.raises(IntegrityError, match="new version segments"), db.connection.begin_nested():
            db.execute("UPDATE segment SET parent_segment_id=id WHERE id='W08-v1-p1'")
        with pytest.raises(IntegrityError), db.connection.begin_nested():
            db.execute("""INSERT INTO segment VALUES
                ('bad','W08-v1','W09-v1-p1','sentence',99,'错配')""")


def test_codepoint_offsets_and_annotation_term_checked_in_db(loaded_db):
    with connect(loaded_db) as db:
        with pytest.raises(IntegrityError, match="codepoint"), db.connection.begin_nested():
            db.execute("""UPDATE pronunciation SET start_offset=999,end_offset=1000
                          WHERE id='W08-v1-p1-s1:py:0'""")
        with pytest.raises(IntegrityError, match="anchor"), db.connection.begin_nested():
            db.execute("""UPDATE teaching_anchor SET start_offset=0,end_offset=1
                          WHERE teaching_content_id='W08-v1-note1'""")
        with pytest.raises(IntegrityError), db.connection.begin_nested():
            db.execute("""UPDATE teaching_anchor SET segment_id='W09-v1-p1'
                          WHERE teaching_content_id='W08-v1-note1'""")


def test_relations_no_self_or_mirror(loaded_db):
    with connect(loaded_db) as db:
        with pytest.raises(IntegrityError), db.connection.begin_nested():
            db.execute("UPDATE person_relation SET to_person_id=from_person_id WHERE id='R01'")
        with pytest.raises(IntegrityError), db.connection.begin_nested():
            db.execute("UPDATE person_relation SET from_person_id='P02',to_person_id='P01' WHERE id='R03'")
        with pytest.raises(IntegrityError), db.connection.begin_nested():
            db.execute("UPDATE person_relation SET directed=1 WHERE id='R03'")


def test_no_ai_review_can_publish_work(loaded_db):
    with connect(loaded_db) as db:
        with pytest.raises(IntegrityError, match="human-approved"), db.connection.begin_nested():
            db.execute("UPDATE work SET status='published' WHERE id='W08'")


def test_source_records_cannot_be_overwritten(loaded_db):
    with connect(loaded_db) as db:
        with pytest.raises(IntegrityError, match="immutable"), db.connection.begin_nested():
            db.execute("UPDATE source_record SET payload='{}'")
        with pytest.raises(IntegrityError, match="cannot be deleted"), db.connection.begin_nested():
            db.execute("DELETE FROM source_record")


def test_media_primary_slot_and_asset_file_ownership(loaded_db):
    with connect(loaded_db) as db:
        media(db, "1")
        media(db, "2")
        cover(db, "cover1", "1")
        with pytest.raises(IntegrityError), db.connection.begin_nested():
            cover(db, "cover2", "2")
        db.execute("UPDATE work_media SET status='withdrawn' WHERE id='cover1'")
        cover(db, "cover2", "2")
        with pytest.raises(IntegrityError), db.connection.begin_nested():
            db.execute("UPDATE work_media SET preferred_file_id='F1' WHERE id='cover2'")
        with pytest.raises(IntegrityError), db.connection.begin_nested():
            db.execute("DELETE FROM media_file WHERE id='F2'")


def test_media_anchor_ownership_and_focus(loaded_db):
    with connect(loaded_db) as db:
        media(db, "1")
        with pytest.raises(IntegrityError), db.connection.begin_nested():
            db.execute("""INSERT INTO work_media
                (id,work_id,work_version_id,segment_id,asset_id,role,position,caption,alt_text,status)
                VALUES ('bad','W08','W09-v1','W09-v1-p1','A1','illustration',0,'说明','替代','draft')""")
        with pytest.raises(IntegrityError), db.connection.begin_nested():
            db.execute("""INSERT INTO person_media
                (id,person_id,asset_id,role,position,caption,alt_text,focal_x,status)
                VALUES ('bad','P01','A1','portrait',0,'说明','替代',1.5,'draft')""")


def test_author_media_urls_and_draft_visibility(loaded_db):
    with connect(loaded_db) as db:
        media(db, "1")
        db.execute("UPDATE media_file SET storage_key=? WHERE id='F1'", ("/art/authors/su-shi-avatar.webp",))
        db.execute("""INSERT INTO person_media
            (id,person_id,asset_id,role,position,caption,alt_text,preferred_file_id,status)
            VALUES ('portrait','P01','A1','portrait_primary',0,'想象图','苏轼想象图','F1','published')""")
        catalog = Catalog(db, preview=True)
        item = next(a for a in catalog.authors() if a["id"] == "P01")
        assert item["media"][0]["url"] == "/art/authors/su-shi-avatar.webp"
        assert "storage_key" not in item["media"][0]
        assert Catalog(db).person("P01", author_only=True) is None
        db.execute("UPDATE media_file SET storage_key=? WHERE id='F1'", ("/private/internal.webp",))
        assert catalog.person("P01")["media"][0]["url"] is None


def test_missing_media_is_not_publishable(loaded_db):
    with connect(loaded_db) as db:
        media(db, "1")
        db.execute("UPDATE media_asset SET lifecycle_status='withdrawn' WHERE id='A1'")
        with pytest.raises(IntegrityError, match="approved asset"), db.connection.begin_nested():
            cover(db, "withdrawn", "1")
