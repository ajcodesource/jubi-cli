from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from jubi.api.core.repository.database import DatabaseController
from jubi.api.core.models.User import User
from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.api.core.services.auth_service import AuthServiceAdmin

router = APIRouter(
    prefix="/auth",
    tags=["jobs"],
)


def get_auth_service():
    with DatabaseController.get_database() as connection:
        auth_repo = AuthRepository(connection)
        service = AuthServiceAdmin(auth_repo)
        yield service


@router.post("/new")
def create_user(
    new_user: User, service: Annotated[AuthServiceAdmin, Depends(get_auth_service)]
):
    res = service._admin_generate_API_key(new_user.username)
    if res is not None:
        return {"result": "success", "date_created": res[0], "api_key": res[1]}
    else:
        return JSONResponse(
            content={"message": "Could not generate an API key. Try again later"},
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
