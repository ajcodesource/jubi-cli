from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool
from jubi.api.core.models.User import User
from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.api.core.services.auth_service import AuthService
from jubi.api.dependencies import get_auth_service


router = APIRouter(
    prefix="/auth",
    tags=["jobs"],
)


@router.post("/new")
def create_user(
    new_user: User, service: Annotated[AuthService, Depends(get_auth_service)]
):
    pass
