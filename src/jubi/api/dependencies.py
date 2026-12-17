from typing import Annotated

from fastapi import Depends, Request, Security
from fastapi.security import APIKeyHeader
from psycopg_pool import ConnectionPool

from jubi.api.config.config import Settings, get_config
from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.api.core.repository.job_repository import JobRepository
from jubi.api.core.repository.resume_repository import ResumeRepository
from jubi.api.core.services.auth_service import AuthService
from jubi.api.core.services.job_service import JobService
from jubi.api.core.services.notification_service import NotificationService
from jubi.api.core.services.resume_service import ResumeService
from jubi.integrations.gemini.llm_client import LLM_Client
from jubi.integrations.notifications import Notifications
from jubi.exceptions.exceptions import JubiAuthenticationError

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def get_pool_connection(request: Request):
    return request.app.state.conn_pool


def get_resume_service(
    conn_pool: Annotated[ConnectionPool, Depends(get_pool_connection)],
    settings: Annotated[Settings, Depends(get_config)],
):
    with conn_pool.connection() as connection:
        repository = ResumeRepository(connection)
        llm = LLM_Client(settings.gemini_api)
        service = ResumeService(resume_repository=repository, llm_client=llm)
        yield service


def get_auth_service(
    conn_pool: Annotated[ConnectionPool, Depends(get_pool_connection)],
):
    with conn_pool.connection() as connection:
        auth_repo = AuthRepository(connection)
        service = AuthService(auth_repo)
        yield service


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


def get_job_service(conn_pool: Annotated[ConnectionPool, Depends(get_pool_connection)]):
    with conn_pool.connection() as connection:
        job_repository = JobRepository(connection)
        service = JobService(job_repository)
        yield service
