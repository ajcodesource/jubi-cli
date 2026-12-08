from pathlib import Path

import psycopg
from psycopg import Connection
from psycopg import sql


DEFAULT_SQL_DIR = Path(__file__).parent / "sql"
SCHEMA_MIGRATION = """

CREATE TABLE IF NOT EXISTS schema_migration(
    schema_version TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

"""

SCHEMA_MIGRATION_APPLIED = """

    INSERT INTO schema_migration (schema_version)
    VALUES(%s);
"""
SCHEMA_MIGRATION_EXISTS = """

        SELECT EXISTS(
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'public'
            AND table_name = 'schema_migration'
            AND table_type = 'BASE TABLE'
        );

        """


class MigrationsRunner(object):
    def __init__(self, connection: Connection, sql_dir: Path | None = None):
        self.db_conn = connection
        self.sql = sql_dir if sql_dir else DEFAULT_SQL_DIR

    def _create_migration_schema(self):
        with self.db_conn.transaction(), self.db_conn.cursor() as cursor:
            cursor.execute(SCHEMA_MIGRATION)

    def _get_applied_versions(self) -> set:
        with self.db_conn.transaction(), self.db_conn.cursor() as cursor:
            cursor.execute("SELECT schema_version FROM schema_migration")
            results = cursor.fetchall()
            version_set = set([file[0] for file in results])
            # print(version_set)
            return version_set

    def _schema_exists(self) -> bool:
        with self.db_conn.transaction(), self.db_conn.cursor() as cursor:
            res = cursor.execute(SCHEMA_MIGRATION_EXISTS).fetchone()
            assert res is not None, "Something Went Wrong While Retrieving the Schema"
            return res[0]

    def _run_SQL(self):
        sql_files = sorted(self.sql.glob("*.sql"))
        if not sql_files:
            raise FileNotFoundError(
                "There are no SQL files in the migrations directory specified. ABORTING"
            )

        applied = self._get_applied_versions()
        for file in sql_files:
            if file.name not in applied:
                with self.db_conn.transaction(), self.db_conn.cursor() as cursor:
                    cursor.execute(file.read_bytes())
                    cursor.execute(SCHEMA_MIGRATION_APPLIED, (file.name,))

    def execute(self):
        if not self._schema_exists():
            self._create_migration_schema()
        self._run_SQL()
