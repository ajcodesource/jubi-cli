from datetime import datetime

from jubi.api.core.repository.auth_repository import AuthRepository
import secrets
import hashlib
from psycopg import Error as PGError


class AuthServiceAdmin:
    def __init__(self, repo: AuthRepository):
        self.repository = repo

    def _admin_generate_API_key(self, username: str) -> tuple[datetime, str] | None:
        api_key = f"jubi_api_{secrets.token_urlsafe(32)}"
        hashed = hashlib.sha256(api_key.encode()).hexdigest()
        date_created = self.repository.add_user(username, hashed)
        if date_created:
            return (date_created, api_key)
        else:
            return None

    def _admin_revoke_API_key(self, username, api_key):
        hashed = hashlib.sha256(api_key.encode()).hexdigest()
        revoked = self.repository.revoke_api_key(username, hashed)
        return revoked

    def authorize_user(self, username, api_key):
        hashed = hashlib.sha256(api_key.encode()).hexdigest()
        row = self.repository.get_hashed_api_key(username)
        if row[0] == hashed and not row[1]:
            return True
        else:
            return False
