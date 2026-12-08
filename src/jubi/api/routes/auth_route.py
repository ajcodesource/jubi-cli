from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool
from jubi.api.core.models.User import User
from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.api.core.services.auth_service import AuthServiceAdmin
import psycopg as postgres


router = APIRouter(
    prefix="/auth",
    tags=["jobs"],
)

def get_pool_connection(request: Request):
    return request.app.state.conn_pool

def get_auth_service(conn_pool: Annotated[ConnectionPool, Depends(get_pool_connection)]):
    with conn_pool.connection() as connection:
        auth_repo = AuthRepository(connection)
        service = AuthServiceAdmin(auth_repo)
        yield service

@router.post("/new")
def create_user(
    new_user: User, service: Annotated[AuthServiceAdmin, Depends(get_auth_service)]
):
    pass
