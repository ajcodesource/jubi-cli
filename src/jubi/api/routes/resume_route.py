import io
from pathlib import Path
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Security,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from psycopg import Connection
from psycopg_pool import ConnectionPool
from pypdf import PdfReader
from pypdf.errors import PyPdfError as PDFError
from jubi.api.config.config import Settings, get_config
from jubi.api.core.models.ResumeAnalysis import ResumeAnalysisRequest
from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.api.core.repository.resume_repository import ResumeRepository
from jubi.api.core.services.auth_service import AuthService
from jubi.api.core.services.notification_service import NotificationService
from jubi.api.core.services.resume_service import ResumeService
from google.genai import errors
import requests as req
from jubi.api.dependencies import (
    get_notification_service,
    get_resume_service,
    get_user_id,
)
from jubi.exceptions.exceptions import (
    JobDescriptionError,
    ResumeAccessError,
    ResumeUploadError,
)
from jubi.integrations.gemini.llm_client import LLM_Client
from jubi.integrations.notifications import Notifications

router = APIRouter(
    prefix="/resume",
    tags=["resume"],
)


@router.post("/")
def upload_resume(
    resume: UploadFile,
    service: Annotated[ResumeService, Depends(get_resume_service)],
    user_id: Annotated[int, Depends(get_user_id)],
):
    if resume.size is None :
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "success": False,
                "message": "Resume file missing",
            },
        )
    elif resume.size is not None and resume.size * (10**-6) <= 2:
        return JSONResponse(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            content={
                "success": False,
                "message": "File too big",
            },
        )


    try:
        reader = PdfReader(io.BytesIO(resume.file.read()))
        resume_text: str = ""
        for page in reader.pages:
            resume_text += page.extract_text()
        resume.file.seek(0)

        service.upload_resume(
            user_id, resume.file.name, resume.file.read(), resume_text
        )
        return {"success": True, "message": "Resume successfully uploaded"}
    except (ResumeAccessError, ResumeUploadError, JobDescriptionError) as e:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "message": "An unexpected server error occurred. Please try again later.",
            },
        )
    except PDFError as e:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "success": False,
                "message": "File uploaded is not a PDF",
            },
        )


@router.get("/")
def get_resumes(
    service: Annotated[ResumeService, Depends(get_resume_service)],
    user_id: Annotated[int, Depends(get_user_id)],
):
    try:
        resumes = [resume for resume in service.get_resumes(user_id)]
        if not resumes:
            raise HTTPException(status_code=404, detail="resumes not found")
        return {"success": True, "resumes": resumes}
    except ResumeUploadError as e:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "resumes": [],
                "success": False,
                "message": "An unexpected server error occurred. Please try again later.",
            },
        )


@router.post("/analyze")
def get_resume_analysis(
    request: ResumeAnalysisRequest,
    service: Annotated[ResumeService, Depends(get_resume_service)],
    notification: Annotated[NotificationService, Depends(get_notification_service)],
    user_id: Annotated[int, Depends(get_user_id)],
):
    notified = True
    try:
        resume_id = request.resume_id if request.resume_id else 1
        response = service.analyze_resume(user_id, resume_id, request.job_description)
    except (errors.ClientError, errors.APIError, errors.ServerError) as e:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "message": "An unexpected server error occurred. Please try again later.",
            },
        )
    except ResumeAccessError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No resumes found"
        )

    try:
        notification.send_analysis_notification(response)
    except req.exceptions.RequestException as e:
        notified = False
    return {"notification_sent": notified, "response": response}
