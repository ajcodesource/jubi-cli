from psycopg import conninfo
import psycopg
from pydantic import SecretStr
import pytest
from jubi.api.config.config import Settings, get_config
from jubi.api.core.repository.database import DatabaseController
from google.genai import errors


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
        connection.execute("DROP TABLE IF EXISTS users, api_keys, status_history, jobs")
        DatabaseController.init_database(connection)
    return connection_string


@pytest.fixture
def connection(use_database):
    """A connection to the test database, opened the same way the app opens one."""
    with DatabaseController.get_database(use_database) as conn:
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
