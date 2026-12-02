from psycopg import conninfo
import psycopg
import pytest
from jubi.api.config.config import Settings, get_config
from jubi.api.core.repository.database import DatabaseController
from google.genai import errors


@pytest.fixture
def settings() -> Settings:
    # get_config() is lru_cached, so this is the same object every module
    # grabbed at import time. Patching attributes on it patches them everywhere.
    return get_config()


@pytest.fixture(autouse=True)
def use_database(monkeypatch, settings):
    connection_string = settings.testdatabase
    db = conninfo.conninfo_to_dict(connection_string).get("dbname", "")
    assert isinstance(db, str) and "test" in db, (
        "Connection String doesnt seem to be a test database"
    )
    monkeypatch.setattr(settings, "database", connection_string)

    with psycopg.connect(connection_string) as connection:
        connection.execute("DROP TABLE IF EXISTS users, api_keys, status_history, jobs")
        DatabaseController.init_database(connection)
        assert DatabaseController.get_database().info.dbname == db
    return connection_string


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
