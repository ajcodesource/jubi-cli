from typing import Annotated

from fastapi import Depends, Request, Security
from fastapi.security import APIKeyHeader
from psycopg import Connection
from psycopg_pool import ConnectionPool

from jubi.api.config.config import Settings, get_config
from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.api.core.repository.job_repository import JobRepository
from jubi.api.core.repository.resume_repository import ResumeRepository
from jubi.api.core.services.auth_service import AuthService
from jubi.api.core.services.job_service import JobService
from jubi.api.core.services.notification_service import NotificationService
from jubi.api.core.services.resume_service import ResumeService
from jubi.exceptions.exceptions import JubiAuthenticationError
from jubi.integrations.gemini.llm_client import LLM_Client
from jubi.integrations.notifications import Notifications

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


# Hands over the pool itself, not a connection, so the caller decides when to
# acquire one. /health needs that to catch a failed acquire and return 503.
def get_pool(request: Request) -> ConnectionPool:
    return request.app.state.conn_pool


# yield a connection to share one connection throughout each dependency
# trace to prevent deadlock
def get_pool_connection(request: Request):
    with request.app.state.conn_pool.connection() as connection:
        yield connection


def get_resume_service(
    conn: Annotated[Connection, Depends(get_pool_connection)],
    settings: Annotated[Settings, Depends(get_config)],
):
    repository = ResumeRepository(conn)
    llm = LLM_Client(settings.gemini_api)
    return ResumeService(resume_repository=repository, llm_client=llm)


def get_auth_service(
    conn: Annotated[Connection, Depends(get_pool_connection)],
):
    return AuthService(AuthRepository(conn))


def get_current_user(
    service: Annotated[AuthService, Depends(get_auth_service)],
    api_key: Annotated[str, Security(api_key_header)],
):
    if api_key is None:
        raise JubiAuthenticationError

    user_id = service.get_user_by_API_key(api_key)
    return user_id


def get_notification_service(settings: Annotated[Settings, Depends(get_config)]):
    notification_handler = Notifications(settings.webhook)
    notification_service = NotificationService(notification_handler)
    return notification_service


def get_job_service(conn: Annotated[Connection, Depends(get_pool_connection)]):
    return JobService(JobRepository(conn))
