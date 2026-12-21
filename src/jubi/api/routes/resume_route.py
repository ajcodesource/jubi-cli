import io
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    UploadFile,
    status,
)
from pypdf import PdfReader
from pypdf.errors import PyPdfError as PDFError

from jubi.api.core.models.resume_analysis import ResumeAnalysisRequest
from jubi.api.core.services.notification_service import NotificationService
from jubi.api.core.services.resume_service import ResumeService
from jubi.api.dependencies import (
    get_current_user,
    get_notification_service,
    get_resume_service,
)
from jubi.exceptions.exceptions import (
    NotificationError,
    ResumeAccessError,
)

router = APIRouter(
    prefix="/resume", tags=["resume"], dependencies=[Depends(get_current_user)]
)


@router.post("/")
def upload_resume(
    resume: UploadFile,
    service: Annotated[ResumeService, Depends(get_resume_service)],
    user_id: Annotated[int, Depends(get_current_user)],
):
    if resume.size is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Resume file missing"
        )
    elif resume.size is not None and resume.size * (10**-6) > 2:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="File too big"
        )

    try:
        reader = PdfReader(io.BytesIO(resume.file.read()))
        resume_text: str = ""
        for page in reader.pages:
            resume_text += page.extract_text()
    except PDFError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File uploaded is not a PDF",
        )

    if resume.filename is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Resume filename missing",
        )

    resume.file.seek(0)
    service.upload_resume(user_id, resume.filename, resume.file.read(), resume_text)
    return {"success": True, "message": "Resume successfully uploaded"}


@router.get("/")
def get_resumes(
    service: Annotated[ResumeService, Depends(get_resume_service)],
    user_id: Annotated[int, Depends(get_current_user)],
):
    resumes = service.get_resumes(user_id)
    if not resumes:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No resumes found"
        )
    return {"success": True, "resumes": resumes}


@router.post("/analyze")
def get_resume_analysis(
    request: ResumeAnalysisRequest,
    service: Annotated[ResumeService, Depends(get_resume_service)],
    notification: Annotated[NotificationService, Depends(get_notification_service)],
    user_id: Annotated[int, Depends(get_current_user)],
):
    try:
        most_recent = service.get_most_recent_resume(user_id).resume_id
        resume_id = request.resume_id if request.resume_id else most_recent

    except ResumeAccessError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No resumes found"
        )

    response = service.analyze_resume(user_id, resume_id, request.job_description)

    notified = True
    try:
        notification.send_analysis_notification(response)
    except NotificationError:
        notified = False
    return {"notification_sent": notified, "response": response}
