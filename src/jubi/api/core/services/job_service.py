from jubi.api.core.models.Job import Job
from jubi.integrations.notifications import Notifications
from jubi.exceptions.exceptions import (
    JobDeletionError,
    JobRetrievalError,
    JobUpdateError,
    JobWriteError,
    JobValidationError,
    NotificationError,
)
from requests.exceptions import RequestException
from psycopg import Error as PGError
import pydantic


class JobService(object):
    def __init__(self, repository):
        self.job_repository = repository

    # click.echo("A job has been added to Jubi. A confirmation message has been sent to Discord!")
    def add_job(self, name, company, date, status):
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

    def get_all_jobs(self, status):
        try:
            result = self.job_repository.list_all_jobs(status)
            return result
        except PGError as e:
            raise JobRetrievalError(f"Error while trying to find jobs. {e}")

    def get_status_history(self, job_id: int):
        try:
            result = self.job_repository.get_status_history(job_id)
            return result
        except PGError as e:
            raise JobRetrievalError(f"Error while trying to find jobs. {e}")

    def delete_job_from_db(self, job_id: int):
        try:
            result = self.job_repository.delete_job(job_id)
            return result
        except PGError as e:
            raise JobDeletionError(f"Error while trying to find job. {e}")

    def update_status(self, job_id: int, new_status: str):
        convert_status = Job.convert(new_status)
        if convert_status is None:
            raise JobValidationError("status is invalid")

        try:
            result = self.job_repository.update_job_status(
                job_id=job_id, new_status=new_status
            )
            return result
        except PGError as e:
            raise JobUpdateError(f"couldnt update")
