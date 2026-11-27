import os
from pathlib import Path
import psycopg
import pytest
from jubi.api.core.repository.database import DatabaseController
from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.api.core.services.auth_service import AuthServiceAdmin
from psycopg import conninfo
from datetime import datetime, timezone

from jubi.exceptions.exceptions import JubiAuthenticationError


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
    connection.execute("""DROP TABLE IF EXISTS api_keys, users, status_history, jobs""")
    DatabaseController.init_database(connection)
    return connection_string


class Test_Auth_Service:
    def test_add_user(self, use_database):
        with psycopg.connect(use_database) as conn:
            username = "akliamrous"
            password = "themostsecurepassword123"
            before = datetime.now(timezone.utc)
            repo = AuthRepository(conn)
            service = AuthServiceAdmin(repo)
            ret = service.add_user(username, password)
            after = datetime.now(timezone.utc)

            assert ret is not None
            assert ret[0] >= before and ret[0] <= after
            assert "jubi_api" in ret[1]

    def test_revoke_api_key(self, use_database):
        with psycopg.connect(use_database) as conn:
            username = "akliamrous"
            password = "themostsecurepassword123"
            repo = AuthRepository(conn)
            service = AuthServiceAdmin(repo)
            ret = service.add_user(username, password)
            assert ret is not None
            api_key = ret[1]
            ret_revoke = service.revoke_API_key(username, password, api_key)
            assert ret_revoke is not None

    def test_authenticate_user(self, use_database):
        with psycopg.connect(use_database) as conn:
            username = "akliamrous"
            password = "themostsecurepassword123"
            repo = AuthRepository(conn)
            service = AuthServiceAdmin(repo)
            ret = service.add_user(username, password)
            assert ret is not None
            api_key = ret[1]

            res = service.authorize_user(username, password, api_key)
            assert res is not None

    def test_authenticate_bad_api_key(self, use_database):
        with psycopg.connect(use_database) as conn:
            username = "akliamrous"
            password = "themostsecurepassword123"
            repo = AuthRepository(conn)
            service = AuthServiceAdmin(repo)
            ret = service.add_user(username, password)
            assert ret is not None

            with pytest.raises(JubiAuthenticationError):
                service.authorize_user(
                    username, password, "jubi_api_fakeapikey123422499585xq0q010"
                )

    def test_authenticate_bad_password(self, use_database):
        with psycopg.connect(use_database) as conn:
            username = "akliamrous"
            password = "themostsecurepassword123"
            repo = AuthRepository(conn)
            service = AuthServiceAdmin(repo)
            ret = service.add_user(username, password)
            assert ret is not None
            api_key = ret[1]

            with pytest.raises(JubiAuthenticationError):
                service.authorize_user(username, "bad_password", api_key)
