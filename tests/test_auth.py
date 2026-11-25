import os
from pathlib import Path
import psycopg
import pytest
from jubi.api.core.repository.database import DatabaseController
from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.api.core.services.auth_service import AuthServiceAdmin
from psycopg import conninfo
from datetime import datetime, timezone


@pytest.fixture(autouse=True)
def use_database(monkeypatch):
    # verify the connection string
    connection_string = os.getenv("TESTDATABASE")
    assert connection_string is not None, "No Test Database Set in ENV"
    database_name = conninfo.conninfo_to_dict(connection_string).get("dbname", "")
    assert isinstance(database_name, str) and "test" in database_name, (
        "this isnt a test database to me"
    )

    monkeypatch.setenv("DATABASE", connection_string)
    connection = psycopg.connect(connection_string)
    connection.execute("""DROP TABLE IF EXISTS users, status_history, jobs""")
    DatabaseController.init_database(connection)
    return connection_string


class Test_Auth_Service:
    def test_create_api_key(self, use_database):
        with psycopg.connect(use_database) as conn:
            username = "akliamrous"
            before = datetime.now(timezone.utc)
            repo = AuthRepository(conn)
            service = AuthServiceAdmin(repo)
            ret = service._admin_generate_API_key(username)
            after = datetime.now(timezone.utc)

            assert ret is not None
            assert ret[0] >= before and ret[0] <= after
            assert "jubi_api" in ret[1]

    def test_revoke_api_key(self, use_database):
        with psycopg.connect(use_database) as conn:
            username = "akliamrous"

            repo = AuthRepository(conn)
            service = AuthServiceAdmin(repo)
            ret = service._admin_generate_API_key(username)
            assert ret is not None
            api_key = ret[1]
            ret_revoke = service._admin_revoke_API_key(username, api_key)
            assert ret_revoke is not None
            assert ret_revoke[2] is not None

    def test_authenticate_user(self, use_database):
        with psycopg.connect(use_database) as conn:
            username = "akliamrous"
            repo = AuthRepository(conn)
            service = AuthServiceAdmin(repo)
            ret = service._admin_generate_API_key(username)
            assert ret is not None
            api_key = ret[1]

            res = service.authorize_user(username, api_key)
            assert res == True

            res_bad = service.authorize_user(
                username, "jubi_api_fakeapikey123422499585xq0q010"
            )
            assert res_bad == False
