import hashlib
import secrets
from datetime import datetime

from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.exceptions.exceptions import (
    JubiAuthenticationError,
    UserAlreadyExistsError,
    UserDoesntExistError,
)
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError


class AuthService:
    def __init__(self, repo: AuthRepository):
        self.repository = repo
        self.password_hasher = PasswordHasher()

    def _generate_api_key(self):
        api_key = f"jubi_api_{secrets.token_urlsafe(32)}"
        hashed_key = hashlib.sha256(api_key.encode()).hexdigest()
        return (api_key, hashed_key)

    def add_user(self, username: str, password: str) -> tuple[datetime, str]:
        api_key, hashed_key = self._generate_api_key()
        # if user already exists, they should have a password hash
        if self.repository.get_password_hash(username):
            raise UserAlreadyExistsError("User already exists")
        password_hash = self.password_hasher.hash(password)
        _, date_created = self.repository.add_user(username, password_hash, hashed_key)

        return (date_created, api_key)

    # Rotate key
    def rotate_key(self, username: str):
        user_id = self.repository.get_user_id_by_username(username)
        if user_id is None:
            raise JubiAuthenticationError("User does not exist")
        else:
            api_key, hash = self._generate_api_key()
            self.repository.rotate_keys(username, hash)
            return api_key

    def get_user_by_API_key(self, api_key):
        hashed = hashlib.sha256(api_key.encode()).hexdigest()
        user = self.repository.get_user_by_api_key(hashed)
        if user is None:
            raise JubiAuthenticationError("User Does Not Exist or Key was revoked")
        else:
            return user
