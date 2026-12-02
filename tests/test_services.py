from datetime import date
from unittest.mock import MagicMock
from pathlib import Path
import psycopg
import pytest
from jubi.api.core.repository.database import DatabaseController
from jubi.api.core.repository import job_repository
from jubi.api.core.repository.resume_repository import ResumeRepository
from jubi.api.core.services import resume_service
from jubi.api.core.services.job_service import JobService
from jubi.exceptions.exceptions import (
    JobDeletionError,
    JobRetrievalError,
    JobUpdateError,
    JobValidationError,
    ResumeUploadError,
)
from jubi.integrations.notifications import Notifications
from google.genai import errors
from jubi.integrations.gemini.llm_client import LLM_Client
import requests as r
from fpdf import FPDF
from psycopg.errors import DatabaseError


def create_fake_resume(dir):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=16)

    # Add a centered title
    pdf.cell(
        w=0,
        h=10,
        text="Hello, World!",
        new_x="LMARGIN",
        new_y="NEXT",
        align="C",
    )

    # Add body text
    pdf.set_font("Helvetica", size=12)
    pdf.multi_cell(
        w=0,
        h=8,
        text="This is a test resume. Perform your analysis as if this were a standard software engineering resume",
    )

    # Save the file

    pdf.output(dir)


class TestResumeService_LLM:
    def test_resume_llm_client_error(self, fake_llm_client_client_error, tmp_path):
        dir = Path(tmp_path / "resumes")
        dir.mkdir(parents=True, exist_ok=True)
        directory = str(dir / "fake_resume.pdf")
        create_fake_resume(directory)

        # Path doesn't automatically create directory, use mkdir

        llm_client = fake_llm_client_client_error
        repo = ResumeRepository(tmp_path / "resumes")
        service = resume_service.ResumeService(repo, llm_client)
        with pytest.raises(errors.ClientError):
            service.analyze_resume("description")

    def test_resume_llm_API_error(self, fake_llm_client_api_error, tmp_path):

        dir = Path(tmp_path / "resumes")
        dir.mkdir(parents=True, exist_ok=True)
        directory = str(dir / "fake_resume.pdf")
        create_fake_resume(directory)

        # Path doesn't automatically create directory, use mkdir

        llm_client = fake_llm_client_api_error
        repo = ResumeRepository(tmp_path / "resumes")
        service = resume_service.ResumeService(repo, llm_client)
        with pytest.raises(errors.APIError):
            service.analyze_resume("description")


class TestAddJob:
    def test_add_bad_job(self):
        with pytest.raises(JobValidationError):
            connection = DatabaseController.get_database()
            repo = job_repository.JobRepository(connection)
            job_service = JobService(repo)
            job_service.add_job(
                "Software Engineer", "Meta", date(2026, 11, 11), "labubu"
            )
            job_service.add_job("Software Engineer", "Meta", "cool date", "labubu")

    def test_add_job_returns_id_on_success(self):
        fake_repo = MagicMock()
        fake_repo.add_job.return_value = 1
        job_service = JobService(fake_repo)
        id_job = job_service.add_job(
            "Software Engineer", "Meta", date(2026, 11, 11), "applied"
        )
        assert id_job == 1


class TestListAllJobs:
    def test_list_jobs(self):
        # call job_service.get_all_jobs and get the rows returned
        # There should only be one job
        connection = DatabaseController.get_database()
        repo = job_repository.JobRepository(connection)
        job_service = JobService(repo)
        job_service.add_job("Software Engineer", "Meta", date(2026, 11, 11), "applied")
        rows = job_service.get_all_jobs([])
        assert len(rows) == 1
        assert [[row[1], row[2], row[3], row[4]] for row in rows] == [
            ["Software Engineer", "Meta", date(2026, 11, 11), "applied"]
        ]

    def test_list_jobs_with_status(self):
        # call job_service.get_all_jobs with bad status
        # check if only one job
        connection = DatabaseController.get_database()
        repo = job_repository.JobRepository(connection)
        job_service = JobService(repo)
        job_service.add_job("Software Engineer", "Meta", date(2026, 11, 11), "applied")
        rows = job_service.get_all_jobs(["oa"])
        assert len(rows) == 0

    def test_list_jobs_with_bad_status_input(self):
        connection = DatabaseController.get_database()
        repo = job_repository.JobRepository(connection)
        job_service = JobService(repo)
        job_service.add_job("Software Engineer", "Meta", date(2026, 11, 11), "applied")
        assert job_service.get_all_jobs(["online aessment"]) == []

    def test_list_jobs_returns_nothing(self):
        connection = DatabaseController.get_database()
        repo = job_repository.JobRepository(connection)
        job_service = JobService(repo)
        assert job_service.get_all_jobs(["Cool", "beans"]) == []

    def test_list_jobs_throws_job_retrieval_error(self):
        fake_repo = MagicMock()
        fake_repo.list_all_jobs.side_effect = DatabaseError("Database Broke :(")
        job_service = JobService(fake_repo)

        with pytest.raises(JobRetrievalError):
            job_service.get_all_jobs([])


class TestUpdateStatus:
    @pytest.mark.parametrize("repo_result", [True, False])
    def test_update_status_returns_repository_result(self, repo_result):
        mock_repo = MagicMock()
        mock_repo.update_job_status.return_value = repo_result
        service = JobService(mock_repo)

        assert service.update_status(1, "interview") is repo_result
        mock_repo.update_job_status.assert_called_once_with(
            job_id=1, new_status="interview"
        )

    def test_update_status_wraps_db_error(self):
        mock_repo = MagicMock()
        mock_repo.update_job_status.side_effect = psycopg.Error("connection lost")
        service = JobService(mock_repo)

        with pytest.raises(JobUpdateError):
            service.update_status(1, "interview")

    def test_update_status_returns_1_row(self):
        # arrange
        connection = DatabaseController.get_database()
        repo = job_repository.JobRepository(connection)
        job_service = JobService(repo)
        job_service.add_job("Software Engineer", "Meta", date(2026, 11, 11), "applied")
        res = job_service.update_status(1, "interview")
        assert res == 1

    def test_update_status_fail_update(self):
        connection = DatabaseController.get_database()
        repo = job_repository.JobRepository(connection)
        job_service = JobService(repo)
        job_service.add_job("Software Engineer", "Meta", date(2026, 11, 11), "applied")
        with pytest.raises(JobValidationError):
            job_service.update_status(1, "banana")


class TestDelete:
    @pytest.mark.parametrize("repo_result", [0])
    def test_delete_job_returns_repo_result(self, repo_result):
        mock_repo = MagicMock()
        mock_repo.delete_job.return_value = repo_result
        service = JobService(mock_repo)

        assert service.delete_job_from_db(1) is repo_result
        mock_repo.delete_job.assert_called_once_with(1)

    def test_delete_job_throws_job_deletion_error(self):
        mock_repo = MagicMock()
        mock_repo.delete_job.side_effect = DatabaseError("database broke :( ")
        service = JobService(mock_repo)
        with pytest.raises(JobDeletionError):
            service.delete_job_from_db(1)


class TestNotifications:
    def test_notification_fail(self, monkeypatch, settings):
        monkeypatch.setattr(settings, "webhook", None)

        with pytest.raises(RuntimeError):
            Notifications()

    def test_notification_fail_add(self, monkeypatch):
        def mock_request_post(*args, **kwargs):
            raise r.exceptions.HTTPError("Discord isn't available right now.")

        monkeypatch.setattr(r, "post", mock_request_post)

        with pytest.raises(r.exceptions.RequestException):
            notifier = Notifications()
            notifier.add_notif("Test", "Company")


class TestResumeService:
    def test_add_resume(self, tmp_path):
        dir = Path(tmp_path / "Fake_Desktop")
        dir.mkdir(parents=True, exist_ok=True)
        directory = str(dir / "fake_resume.pdf")
        create_fake_resume(directory)

        # add the resume
        resume = dir / "fake_resume.pdf"

        repo = ResumeRepository(tmp_path / "resumes")
        client = LLM_Client()
        service = resume_service.ResumeService(repo, client)
        try:
            service.upload_resume(resume)
        except OSError as e:
            pytest.fail(f"Unexpected OSError Raised {e}")

        # get resumes
        resume_list = service.get_resumes()
        assert len(resume_list) == 1
        assert "fake_resume.pdf" in str(resume_list[0])
        assert Path(tmp_path / "resumes" / "fake_resume.pdf") == resume_list[0]

    def test_add_resume_does_not_exist(self, tmp_path):
        # add the resume

        with pytest.raises(ResumeUploadError):
            dir = Path(tmp_path / "Fake_Desktop")
            dir.mkdir(parents=True, exist_ok=True)
            resume = dir / "fake_resume.pdf"
            repo = ResumeRepository(tmp_path / "resumes")
            client = LLM_Client()
            service = resume_service.ResumeService(repo, client)
            service.upload_resume(resume)
