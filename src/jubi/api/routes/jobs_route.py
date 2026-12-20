from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from jubi.api.core.models.job import Job
from jubi.api.core.services.job_service import JobService
from jubi.api.core.services.notification_service import NotificationService
from jubi.api.dependencies import (
    get_current_user,
    get_job_service,
    get_notification_service,
)
from jubi.exceptions.exceptions import NotificationError

router = APIRouter(
    prefix="/jobs", tags=["jobs"], dependencies=[Depends(get_current_user)]
)


@router.get("/")
def jobs(
    service: Annotated[JobService, Depends(get_job_service)],
    user_id: Annotated[int, Depends(get_current_user)],
):
    result = service.get_all_jobs(user_id, [])
    return [
        (
            row[0],
            Job(name=row[1], company=row[2], date_applied=row[3], status=row[4]),
        )
        for row in result
    ]


@router.get("/history")
def status_history(
    job_id: int,
    service: Annotated[JobService, Depends(get_job_service)],
    user_id: Annotated[int, Depends(get_current_user)],
):
    rows = service.get_status_history(user_id, job_id)
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
        )
    return {
        "job_name": rows[0][0],
        "company": rows[0][1],
        "history": [
            {"date_change": row[4], "prev": row[2], "new": row[3]} for row in rows
        ],
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
def add_job(
    job: Job,
    service: Annotated[JobService, Depends(get_job_service)],
    notification: Annotated[NotificationService, Depends(get_notification_service)],
    user_id: Annotated[int, Depends(get_current_user)],
):
    service.add_job(user_id, job.name, job.company, job.date_applied, job.status)

    notified = True
    try:
        notification.send_add_notification(job.name, job.company)
    except NotificationError:
        notified = False

    return {
        "posted_job": job,
        "notification_sent": notified,
        "success": True,
        "message": "Job successfully added.",
    }


@router.delete("/", status_code=status.HTTP_200_OK)
def delete_job(
    job_id: int,
    service: Annotated[JobService, Depends(get_job_service)],
    user_id: Annotated[int, Depends(get_current_user)],
):
    if service.delete_job_from_db(user_id, job_id) == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
        )
    return {"job_id": job_id, "deleted": True}


@router.patch("/", status_code=status.HTTP_200_OK)
def update_job_status(
    job_id: int,
    new_status: str,
    service: Annotated[JobService, Depends(get_job_service)],
    user_id: Annotated[int, Depends(get_current_user)],
):
    if service.update_status(user_id, job_id, new_status) == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
        )
    return {"job_id": job_id, "new status": new_status, "updated": True}
