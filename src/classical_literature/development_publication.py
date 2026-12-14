"""Enable single-user development publication without altering review evidence."""
import argparse
import json

from .db import PROJECT_ROOT, connect

TABLES = (
    'person', 'author_profile', 'work_version', 'work', 'event', 'person_relation',
    'person_work_relation', 'author_catalog_entry', 'pronunciation', 'teaching_content',
    'journey_stop', 'work_life_context', 'work_quote', 'editorial_article',
)


def apply_development_publication(path=None, *, database, schema, dry_run=False):
    source = (PROJECT_ROOT / 'db/schema.sql').read_text()
    policy = source.split('-- BEGIN DEVELOPMENT CONTENT POLICY', 1)[1].split('-- END DEVELOPMENT CONTENT POLICY', 1)[0]
    with connect(path) as db:
        target = db.execute('SELECT current_database(),current_schema()').fetchone()
        if tuple(target) != (database, schema):
            raise ValueError('Database or schema does not match the confirmed target')
        db.begin_import()
        before = db.execute("""SELECT count(*),md5(string_agg(md5(id || display_text),'' ORDER BY id)) FROM work_version""").fetchone()
        reviews_before = db.execute("""SELECT count(*),md5(string_agg(md5(row_to_json(r)::text),'' ORDER BY work_version_id)) FROM work_review r""").fetchone()
        if db.execute("SELECT to_regclass('content_settings')").fetchone()[0] is None:
            db.connection.exec_driver_sql(policy)
        db.execute('UPDATE content_settings SET auto_publish=TRUE WHERE id=1')
        updated = {}
        for table in TABLES:
            count = db.execute(f"SELECT count(*) FROM {table} WHERE status IN ('draft','reviewing')").fetchone()[0]
            db.execute(f"UPDATE {table} SET status='published' WHERE status IN ('draft','reviewing')")
            updated[table] = count
        after = db.execute("""SELECT count(*),md5(string_agg(md5(id || display_text),'' ORDER BY id)) FROM work_version""").fetchone()
        reviews_after = db.execute("""SELECT count(*),md5(string_agg(md5(row_to_json(r)::text),'' ORDER BY work_version_id)) FROM work_review r""").fetchone()
        if tuple(before) != tuple(after) or tuple(reviews_before) != tuple(reviews_after):
            raise ValueError('Work text or review evidence changed')
        for table in TABLES:
            if db.execute(f"SELECT count(*) FROM {table} WHERE status IN ('draft','reviewing')").fetchone()[0]:
                raise ValueError('Unpublished content remains in ' + table)
        db.check_constraints()
        db.rollback() if dry_run else db.commit()
        return {'status': 'dry_run' if dry_run else 'applied', 'database': database, 'schema': schema,
                'updated': updated, 'text_and_review_evidence_preserved': True}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', required=True)
    parser.add_argument('--schema', required=True)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(apply_development_publication(database=args.database, schema=args.schema,
                                                   dry_run=args.dry_run), ensure_ascii=False, indent=2))
