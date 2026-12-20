import pydantic
from psycopg import Error as PGError

from jubi.api.core.models.job import Job
from jubi.exceptions.exceptions import (
    JobDeletionError,
    JobRetrievalError,
    JobUpdateError,
    JobValidationError,
    JobWriteError,
)


class JobService:
    def __init__(self, repository):
        self.job_repository = repository

    def add_job(self, user_id: int, name, company, date, status):
        try:
            normalized_job_status = Job.convert(status)
            if normalized_job_status is None:
                raise JobValidationError("Status Invalid")

            validated_model = Job(
                name=name,
                company=company,
                date_applied=date,
                status=normalized_job_status,
            )
            job_id = self.job_repository.add_job(
                user_id,
                validated_model.name,
                validated_model.company,
                validated_model.date_applied,
                validated_model.status,
            )
            return job_id

        except pydantic.ValidationError as e:
            raise JobValidationError(f"Job could not be validated {e}")
        except PGError as e:
            raise JobWriteError(f"Failed to write job {e}")

    def get_all_jobs(self, user_id: int, status):
        try:
            result = self.job_repository.list_all_jobs(user_id, status)
            return result
        except PGError as e:
            raise JobRetrievalError(f"Error while trying to find jobs. {e}")

    def get_status_history(self, user_id: int, job_id: int):
        try:
            result = self.job_repository.get_status_history(user_id, job_id)
            return result
        except PGError as e:
            raise JobRetrievalError(f"Error while trying to find jobs. {e}")

    def delete_job_from_db(self, user_id: int, job_id: int):
        try:
            result = self.job_repository.delete_job(user_id, job_id)
            return result
        except PGError as e:
            raise JobDeletionError(f"Error while trying to find job. {e}")

    def update_status(self, user_id: int, job_id: int, new_status: str):
        convert_status = Job.convert(new_status)
        if convert_status is None:
            raise JobValidationError("status is invalid")

        try:
            result = self.job_repository.update_job_status(
                user_id=user_id, job_id=job_id, new_status=new_status
            )
            return result
        except PGError:
            raise JobUpdateError("couldnt update")
