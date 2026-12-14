import os
import re
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete
from sqlalchemy.engine import make_url

from app.persistence.database import DatabaseManager, normalize_database_url
from app.persistence.model_registry import metadata

SERVER_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def postgres_database():
    """Destructive auth test fixture: never infer a URL from application settings.

    Only explicitly selected dedicated test databases are accepted. This fixture
    migrates and clears auth/infrastructure tables, never creates/drops a database.
    Do not run simultaneous test jobs against the same database.
    """
    supplied = os.environ.get("TEST_DATABASE_URL")
    if not supplied:
        pytest.skip("Set TEST_DATABASE_URL to a dedicated PostgreSQL test database")
    url = make_url(normalize_database_url(supplied))
    if not url.database or not re.search(r"(^test$|^test_|_test$)", url.database):
        pytest.fail("TEST_DATABASE_URL must name a dedicated test/test_*/ *_test database")
    migration = Config(str(SERVER_ROOT / "alembic.ini"))
    migration.attributes["database_url"] = supplied
    command.upgrade(migration, "head")
    database = DatabaseManager(supplied)

    def clear_tables():
        # 仅操作上面显式校验过的独立测试库，按外键逆序清理业务与检查点。
        with database.sessions.begin() as session:
            for table in reversed(metadata.sorted_tables):
                if table.name != "checkpoint_migrations":
                    session.execute(delete(table))

    clear_tables()
    try:
        yield database
    finally:
        clear_tables()
        database.close()
