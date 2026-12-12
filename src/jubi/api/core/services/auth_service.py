from datetime import datetime

from jubi.api.core.repository.auth_repository import AuthRepository
import secrets
import hashlib
from psycopg import Error as PGError
from jubi.exceptions.exceptions import (
    JubiAuthenticationError,
    UserAlreadyExistsError,
    UserDoesntExistError,
    UnauthorizedUserError,
)


class AuthService:
    def __init__(self, repo: AuthRepository):
        self.repository = repo

    def _generate_api_key(self):
        api_key = f"jubi_api_{secrets.token_urlsafe(32)}"
        hashed_key = hashlib.sha256(api_key.encode()).hexdigest()
        return (api_key, hashed_key)

    def add_user(self, username: str, password: str) -> tuple[datetime, str]:
        api_key, hashed_key = self._generate_api_key()
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        # if user already exists, they should have a password hash

        if self.repository.get_password_hash(username):
            raise UserAlreadyExistsError("User already exists")

        _, date_created = self.repository.add_user(username, password_hash, hashed_key)

        return (date_created, api_key)

    # Generate key for existing user
    def generate_new_user_key(self, username, password):
        new_api_key, new_api_key_hash = self._generate_api_key()
        hash_pwd = hashlib.sha256(password.encode()).hexdigest()
        self.authorize_user(username, password)
        success = self.repository.add_new_api_key(username, hash_pwd, new_api_key_hash)
        if success:
            return (success[1], new_api_key)
        else:
            raise UserDoesntExistError("User does not exist")

    def revoke_API_key(self, username, password, api_key):
        hashed_api = hashlib.sha256(api_key.encode()).hexdigest()
        self.authorize_user(username, password, api_key)
        revoked = self.repository.revoke_api_key(hashed_api)
        if revoked is None:
            raise UserDoesntExistError("User Does Not Exist")
        else:
            return revoked

    def authorize_user(self, username: str, password: str, api_key: str | None = None):
        if api_key is not None:
            hashed_api_key = hashlib.sha256(api_key.encode()).hexdigest()
            password_hash = hashlib.sha256(password.encode()).hexdigest()
            user_password_hash = self.repository.get_password_hash(username)
            if user_password_hash is None:
                raise JubiAuthenticationError("Invalid Credentials")

            elif user_password_hash != password_hash:
                raise JubiAuthenticationError("Invalid Credentials")

            user_api_key = self.repository.get_hashed_api_key(username, password_hash)
            if user_api_key is None:
                raise JubiAuthenticationError("Invalid Credentials")
            else:
                real_api_key, revoked_on = user_api_key
                if real_api_key == hashed_api_key and not revoked_on:
                    return (username, api_key)
                else:
                    raise JubiAuthenticationError("Invalid Credentials")
        else:
            password_hash = hashlib.sha256(password.encode()).hexdigest()
            user_password_hash = self.repository.get_password_hash(username)
            if user_password_hash is None:
                raise JubiAuthenticationError("Invalid Credentials")

            elif user_password_hash != password_hash:
                raise JubiAuthenticationError("Invalid Credentials")
            else:
                return (username, api_key)

    def get_user_by_API_key(self, api_key):
        hashed = hashlib.sha256(api_key.encode()).hexdigest()
        user = self.repository.get_user_by_api_key(hashed)
        if not user:
            raise JubiAuthenticationError("User Does Not Exist or Key was revoked")
        else:
            return user
