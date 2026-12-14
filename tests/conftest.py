import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

from classical_literature.db import database_path, engine_for, initialize
from classical_literature.importer import import_package

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples" / "v1"


@pytest.fixture
def isolated_db():
    base = database_path(os.environ.get("TEST_DATABASE_URL"))
    schema = "test_" + uuid.uuid4().hex
    engine = engine_for(base)
    with engine.begin() as db:
        db.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    url = make_url(base).update_query_dict({"options": f"-csearch_path={schema}"}).render_as_string(hide_password=False)
    try:
        yield url
    finally:
        engine_for(url).dispose()
        with engine.begin() as db:
            db.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')


@pytest.fixture
def empty_db(isolated_db):
    initialize(isolated_db)
    # 历史导入和隔离测试显式采用审核模式；单人开发默认自动发布。
    with engine_for(isolated_db).begin() as db:
        db.exec_driver_sql("UPDATE content_settings SET auto_publish=FALSE WHERE id=1")
    return isolated_db


@pytest.fixture
def loaded_db(empty_db):
    import_package(empty_db, SAMPLES)
    return empty_db
