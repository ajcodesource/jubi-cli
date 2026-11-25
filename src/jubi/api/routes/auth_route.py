from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from jubi.api.core.repository.database import DatabaseController


router = APIRouter(
    prefix="/auth",
    tags=["jobs"],
)
