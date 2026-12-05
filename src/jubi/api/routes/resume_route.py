from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from jubi.api.config.config import Settings, get_config
from jubi.api.core.models.ResumeAnalysis import ResumeAnalysisRequest
from jubi.api.core.repository.resume_repository import ResumeRepository
from jubi.api.core.services.notification_service import NotificationService
from jubi.api.core.services.resume_service import ResumeService
from google.genai import errors
import requests as req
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


def get_notification_service(settings: Annotated[Settings, Depends(get_config)]):
    notification_handler = Notifications(settings.webhook)
    notification_service = NotificationService(notification_handler)
    return notification_service


def get_resume_service(settings: Annotated[Settings, Depends(get_config)]):
    repository = ResumeRepository()
    llm = LLM_Client(settings.gemini_api)
    service = ResumeService(resume_repository=repository, llm_client=llm)
    return service


@router.post("/upload")
def upload_resume(
    resume_path: str, service: Annotated[ResumeService, Depends(get_resume_service)]
):
    try:
        service.upload_resume(Path(resume_path))
        return {"success": True, "message": "Resume successfully uploaded"}
    except (ResumeAccessError, ResumeUploadError, JobDescriptionError) as e:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "message": "An unexpected server error occurred. Please try again later.",
            },
        )


@router.get("/")
def get_resumes(service: Annotated[ResumeService, Depends(get_resume_service)]):
    try:
        resumes = [Path(resume).name for resume in service.get_resumes()]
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
):
    notified = True
    try:
        response = service.analyze_resume(request.job_description)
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
