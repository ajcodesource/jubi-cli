from datetime import datetime
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool
from jubi.api.core.models.User import User
from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.api.core.services.auth_service import AuthService
from jubi.api.dependencies import get_auth_service
from jubi.exceptions.exceptions import UserAlreadyExistsError


router = APIRouter(
    prefix="/auth",
    tags=["auth"],
)


@router.post("/new")
def create_user(
    new_user: User, service: Annotated[AuthService, Depends(get_auth_service)]
):
    try:
        account: tuple[datetime, str] | None = service.add_user(
            new_user.username, new_user.password
        )
        date_created, api_key = account
        return {"date created": date_created, "api key": api_key}

    except UserAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="User already exists"
        )
