from functools import _lru_cache_wrapper
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool
from jubi.api.core.repository.database import DatabaseController
from jubi.api.core.repository.job_repository import JobRepository
from jubi.api.core.services.notification_service import NotificationService
from jubi.api.core.services.job_service import JobService
from jubi.api.core.models.Job import Job
from psycopg import Error
from jubi.exceptions.exceptions import (
    JobDeletionError,
    JobRetrievalError,
    JobUpdateError,
    JobWriteError,
    JobValidationError,
    NotificationError,
)
from jubi.api.config.config import Settings, get_config
from jubi.integrations.notifications import Notifications

router = APIRouter(
    prefix="/jobs",
    tags=["jobs"],
)


def get_pool_connection(request: Request):
    return request.app.state.conn_pool


def get_notification_service(settings: Annotated[Settings, Depends(get_config)]):
    notification_handler = Notifications(settings.webhook)
    notification_service = NotificationService(notification_handler)
    return notification_service


def get_job_service(conn_pool: Annotated[ConnectionPool, Depends(get_pool_connection)]):
    with conn_pool.connection() as connection:
        job_repository = JobRepository(connection)
        service = JobService(job_repository)
        yield service


@router.get("/")
def jobs(service: Annotated[JobService, Depends(get_job_service)]):
    try:
        result = service.get_all_jobs([])
        if result == []:
            return []
        else:
            response = [
                (
                    row[0],
                    Job(
                        name=row[1], company=row[2], date_applied=row[3], status=row[4]
                    ),
                )
                for row in result
            ]
            return response
    except JobRetrievalError:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "jobs": [],
                "success": False,
                "message": "An unexpected server error occurred. Please try again later.",
            },
        )


@router.get("/history")
def status_history(
    job_id: int, service: Annotated[JobService, Depends(get_job_service)]
):
    try:
        rows = service.get_status_history(job_id)
    except JobRetrievalError:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "jobs": [],
                "success": False,
                "message": "An unexpected server error occurred. Please try again later.",
            },
        )
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
        )
    else:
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
):
    notified = True
    try:
        service.add_job(job.name, job.company, job.date_applied, job.status)

    except JobWriteError as e:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "posted_job": None,
                "notification_sent": False,
                "success": False,
                "message": "An unexpected server error occurred. Please try again later.",
            },
        )
    except JobValidationError as e:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "posted_job": None,
                "notification_sent": False,
                "success": False,
                "message": "An unexpected server error occurred. Please try again later.",
            },
        )

    try:
        notification.send_add_notification(job.name, job.company)

    except NotificationError as e:
        notified = False

    return {
        "posted_job": job,
        "notification_sent": notified,
        "success": True,
        "message": "Job successfully added.",
    }


@router.delete("/", status_code=status.HTTP_200_OK)
def delete_job(job_id: int, service: Annotated[JobService, Depends(get_job_service)]):
    try:
        deleted_count = service.delete_job_from_db(job_id)
        if deleted_count != 0:
            return {"job_id": job_id, "deleted": True}
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
            )

    except JobDeletionError:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "message": "An unexpected server error occurred. Please try again later.",
            },
        )


@router.patch("/", status_code=status.HTTP_200_OK)
def update_job_status(
    job_id: int,
    new_status: str,
    service: Annotated[JobService, Depends(get_job_service)],
):
    try:
        rows = service.update_status(job_id, new_status)
        if rows != 0:
            return {"job_id": job_id, "new status": new_status, "updated": True}
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
            )
    except JobUpdateError:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "updated job": False,
                "success": False,
                "message": "An unexpected server error occurred. Please try again later.",
            },
        )
    except JobValidationError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Validation error"
        )
