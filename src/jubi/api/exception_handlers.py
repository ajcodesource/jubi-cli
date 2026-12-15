import logging

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exception_handlers import http_exception_handler
from google.genai import errors

from jubi.exceptions.exceptions import (
    JobDeletionError,
    JobDescriptionError,
    JobRetrievalError,
    JobUpdateError,
    JobValidationError,
    JobWriteError,
    JubiAuthenticationError,
    ResumeAccessError,
    ResumeNotFoundError,
    ResumeUploadError,
    UserAlreadyExistsError,
)

logger = logging.getLogger(__name__)

SERVER_ERROR_DETAIL = "An unexpected server error occurred. Please try again later."

SERVER_ERRORS = (
    JobWriteError,
    JobRetrievalError,
    JobDeletionError,
    JobUpdateError,
    ResumeAccessError,
    ResumeUploadError,
    JobDescriptionError,
    errors.APIError,  # also covers Gemini's ClientError and ServerError
)

# error -> (status code, detail shown to the user)
CLIENT_ERRORS = {
    JobValidationError: (status.HTTP_400_BAD_REQUEST, "Validation error"),
    UserAlreadyExistsError: (status.HTTP_409_CONFLICT, "User already exists"),
    JubiAuthenticationError: (status.HTTP_401_UNAUTHORIZED, "Invalid credentials"),
    ResumeNotFoundError: (status.HTTP_404_NOT_FOUND, "No resumes were found"),
}


async def server_error_handler(request: Request, exc: Exception):
    logger.error("%s %s failed", request.method, request.url.path, exc_info=exc)
    return await http_exception_handler(
        request,
        HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=SERVER_ERROR_DETAIL,
        ),
    )


def _client_error_handler(status_code: int, detail: str):
    async def handler(request: Request, exc: Exception):
        return await http_exception_handler(
            request, HTTPException(status_code=status_code, detail=detail)
        )

    return handler


def register_exception_handlers(app: FastAPI) -> None:
    for error in SERVER_ERRORS:
        app.add_exception_handler(error, server_error_handler)
    for error, (status_code, detail) in CLIENT_ERRORS.items():
        app.add_exception_handler(error, _client_error_handler(status_code, detail))
