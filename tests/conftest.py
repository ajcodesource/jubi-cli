from psycopg import conninfo
import psycopg
from pydantic import SecretStr
import pytest
import psycopg as postgres
from jubi.api.config.config import Settings, get_config
from google.genai import errors

from jubi.api.core.repository.migrations.runner import MigrationsRunner


@pytest.fixture
def settings() -> Settings:
    return get_config()


@pytest.fixture(autouse=True)
def use_database(settings):
    """Reset the test database's tables and return its connection string."""
    connection_string = settings.testdatabase
    db = conninfo.conninfo_to_dict(connection_string).get("dbname", "")
    assert isinstance(db, str) and "test" in db, (
        "Connection String doesnt seem to be a test database"
    )

    with psycopg.connect(connection_string) as connection:
        connection.execute(
            "DROP TABLE IF EXISTS schema_migration, resumes, users, api_keys, status_history, jobs"
        )
        migration_runner = MigrationsRunner(connection)
        migration_runner.execute()
    return connection_string


@pytest.fixture
def user_id(connection) -> int:
    """Insert a user so rows that reference users(user_id) can be added."""
    row = connection.execute(
        "INSERT INTO users (username, password) VALUES (%s, %s) RETURNING user_id",
        ("test_user", "hashed_password"),
    ).fetchone()
    assert row is not None
    return row[0]


@pytest.fixture
def other_user_id(connection) -> int:
    row = connection.execute(
        "INSERT INTO users (username, password) VALUES (%s, %s) RETURNING user_id",
        ("other_user", "hashed_password"),
    ).fetchone()
    assert row is not None
    return row[0]


@pytest.fixture
def connection(use_database):
    """A connection to the test database, opened the same way the app opens one."""
    with postgres.connect(use_database, autocommit=True) as conn:
        yield conn


@pytest.fixture
def api_key(settings) -> SecretStr:
    return settings.gemini_api


@pytest.fixture
def webhook(settings):
    return settings.webhook


@pytest.fixture
def fake_llm_client_client_error():
    class Fake_LLM_Client:
        def __init__(self):
            pass

        def send_prompt(*args, **kwargs):
            raise errors.ClientError(400, "Client Error")

    llm_client = Fake_LLM_Client()
    return llm_client


@pytest.fixture
def fake_llm_client_api_error():
    class Fake_LLM_Client:
        def __init__(self):
            pass

        def send_prompt(*args, **kwargs):
            raise errors.APIError(500, "API Error")

    llm_client = Fake_LLM_Client()
    return llm_client
