"""Auth wiring tests: real AuthRepository + real AuthService + real Postgres.

Only the whole flow lives here. The logic is tested in test_services.py
(TestAuthService, mock repository) and the SQL in test_repositories.py
(TestAuthRepository). Keep this file to a couple of tests.

Needs: AuthRepository, AuthService, JubiAuthenticationError, and the
`connection` fixture from conftest.py (it opens the connection the way the app does).
"""


import pytest

from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.api.core.services.auth_service import AuthService
from jubi.exceptions.exceptions import JubiAuthenticationError


class TestAuthFlow:
    def test_new_users_key_authenticates(self, connection):
        # service.add_user(...) -> take the plaintext key it returns ->
        # service.get_user_by_API_key(key) returns that user's id.
        # This proves the key is hashed the same way when it's stored and when
        # it's looked up.
        auth_repo = AuthRepository(connection)
        auth_service = AuthService(auth_repo)

        _, api_key = auth_service.add_user("akliamrous", "password")


        assert auth_service.get_user_by_API_key(api_key) == 1


    def test_rotate_key_replaces_old_key(self, connection):
        # add_user -> rotate_key(username) -> the old key now raises
        # JubiAuthenticationError, and the new key returns the user's id.
        auth_repo = AuthRepository(connection)
        auth_service = AuthService(auth_repo)
        
        _, api_key = auth_service.add_user("akliamrous", "password")

        new_key = auth_service.rotate_key("akliamrous")

        with pytest.raises(JubiAuthenticationError):
            auth_service.get_user_by_API_key(api_key)

        assert auth_service.get_user_by_API_key(new_key) == 1
