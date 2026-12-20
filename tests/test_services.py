from datetime import UTC, date, datetime
from unittest.mock import MagicMock

import psycopg
import pytest
import requests as r
from argon2 import PasswordHasher
from fpdf import FPDF
from google.genai import errors
from psycopg.errors import DatabaseError

from jubi.api.core.models.resume import Resume
from jubi.api.core.repository import job_repository
from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.api.core.services import resume_service
from jubi.api.core.services.auth_service import AuthService
from jubi.api.core.services.job_service import JobService
from jubi.api.core.services.notification_service import NotificationService
from jubi.exceptions.exceptions import (
    JobDeletionError,
    JobRetrievalError,
    JobUpdateError,
    JobValidationError,
    JubiAuthenticationError,
    NotificationError,
    ResumeAccessError,
    ResumeNotFoundError,
    ResumeUploadError,
    UserAlreadyExistsError,
)
from jubi.integrations.notifications import Notifications


def create_fake_resume() -> bytes:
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

    return bytes(pdf.output())


class TestResumeService_LLM:
    def test_resume_llm_client_error(self, fake_llm_client_client_error):
        mock_repo = MagicMock()
        mock_repo.get_resume_content.return_value = create_fake_resume()
        service = resume_service.ResumeService(mock_repo, fake_llm_client_client_error)
        with pytest.raises(errors.ClientError):
            service.analyze_resume(1, 1, "description")

    def test_resume_llm_API_error(self, fake_llm_client_api_error):
        mock_repo = MagicMock()
        mock_repo.get_resume_content.return_value = create_fake_resume()
        service = resume_service.ResumeService(mock_repo, fake_llm_client_api_error)
        with pytest.raises(errors.APIError):
            service.analyze_resume(1, 1, "description")


class TestAddJob:
    def test_add_bad_job(self, connection, user_id):
        with pytest.raises(JobValidationError):
            repo = job_repository.JobRepository(connection)
            job_service = JobService(repo)
            job_service.add_job(
                user_id, "Software Engineer", "Meta", date(2026, 11, 11), "labubu"
            )
            job_service.add_job(
                user_id, "Software Engineer", "Meta", "cool date", "labubu"
            )

    def test_add_job_returns_id_on_success(self):
        fake_repo = MagicMock()
        fake_repo.add_job.return_value = 1
        job_service = JobService(fake_repo)
        id_job = job_service.add_job(
            1, "Software Engineer", "Meta", date(2026, 11, 11), "applied"
        )
        assert id_job == 1


class TestListAllJobs:
    def test_list_jobs(self, connection, user_id):
        # call job_service.get_all_jobs and get the rows returned
        # There should only be one job
        repo = job_repository.JobRepository(connection)
        job_service = JobService(repo)
        job_service.add_job(
            user_id, "Software Engineer", "Meta", date(2026, 11, 11), "applied"
        )
        rows = job_service.get_all_jobs(user_id, [])
        assert len(rows) == 1
        assert [[row[1], row[2], row[3], row[4]] for row in rows] == [
            ["Software Engineer", "Meta", date(2026, 11, 11), "applied"]
        ]

    def test_list_jobs_with_status(self, connection, user_id):
        # call job_service.get_all_jobs with bad status
        # check if only one job
        repo = job_repository.JobRepository(connection)
        job_service = JobService(repo)
        job_service.add_job(
            user_id, "Software Engineer", "Meta", date(2026, 11, 11), "applied"
        )
        rows = job_service.get_all_jobs(user_id, ["oa"])
        assert len(rows) == 0

    def test_list_jobs_with_bad_status_input(self, connection, user_id):
        repo = job_repository.JobRepository(connection)
        job_service = JobService(repo)
        job_service.add_job(
            user_id, "Software Engineer", "Meta", date(2026, 11, 11), "applied"
        )
        assert job_service.get_all_jobs(user_id, ["online aessment"]) == []

    def test_list_jobs_returns_nothing(self, connection, user_id):
        repo = job_repository.JobRepository(connection)
        job_service = JobService(repo)
        assert job_service.get_all_jobs(user_id, ["Cool", "beans"]) == []

    def test_list_jobs_throws_job_retrieval_error(self):
        fake_repo = MagicMock()
        fake_repo.list_all_jobs.side_effect = DatabaseError("Database Broke :(")
        job_service = JobService(fake_repo)

        with pytest.raises(JobRetrievalError):
            job_service.get_all_jobs(1, [])


class TestUpdateStatus:
    @pytest.mark.parametrize("repo_result", [True, False])
    def test_update_status_returns_repository_result(self, repo_result):
        mock_repo = MagicMock()
        mock_repo.update_job_status.return_value = repo_result
        service = JobService(mock_repo)

        assert service.update_status(1, 1, "interview") is repo_result
        mock_repo.update_job_status.assert_called_once_with(
            user_id=1, job_id=1, new_status="interview"
        )

    def test_update_status_wraps_db_error(self):
        mock_repo = MagicMock()
        mock_repo.update_job_status.side_effect = psycopg.Error("connection lost")
        service = JobService(mock_repo)

        with pytest.raises(JobUpdateError):
            service.update_status(1, 1, "interview")

    def test_update_status_returns_1_row(self, connection, user_id):
        # arrange
        repo = job_repository.JobRepository(connection)
        job_service = JobService(repo)
        job_service.add_job(
            user_id, "Software Engineer", "Meta", date(2026, 11, 11), "applied"
        )
        res = job_service.update_status(user_id, 1, "interview")
        assert res == 1

    def test_update_status_fail_update(self, connection, user_id):
        repo = job_repository.JobRepository(connection)
        job_service = JobService(repo)
        job_service.add_job(
            user_id, "Software Engineer", "Meta", date(2026, 11, 11), "applied"
        )
        with pytest.raises(JobValidationError):
            job_service.update_status(user_id, 1, "banana")


class TestDelete:
    @pytest.mark.parametrize("repo_result", [0])
    def test_delete_job_returns_repo_result(self, repo_result):
        mock_repo = MagicMock()
        mock_repo.delete_job.return_value = repo_result
        service = JobService(mock_repo)

        assert service.delete_job_from_db(1, 1) is repo_result
        mock_repo.delete_job.assert_called_once_with(1, 1)

    def test_delete_job_throws_job_deletion_error(self):
        mock_repo = MagicMock()
        mock_repo.delete_job.side_effect = DatabaseError("database broke :( ")
        service = JobService(mock_repo)
        with pytest.raises(JobDeletionError):
            service.delete_job_from_db(1, 1)


class TestNotifications:
    def test_notification_fail_add(self, monkeypatch, webhook):
        def mock_request_post(*args, **kwargs):
            raise r.exceptions.HTTPError("Discord isn't available right now.")

        monkeypatch.setattr(r, "post", mock_request_post)

        with pytest.raises(NotificationError):
            notif_handler = Notifications(webhook)
            notifier = NotificationService(notif_handler)

            notifier.send_add_notification("Test", "Company")


UPLOADED_ON = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


class TestResumeService:
    def test_upload_resume_calls_repo(self):
        mock_repo = MagicMock()
        service = resume_service.ResumeService(mock_repo, MagicMock())
        content = create_fake_resume()

        service.upload_resume(1, "fake_resume.pdf", content, "resume text")

        mock_repo.add_resume.assert_called_once_with(
            1, "fake_resume.pdf", content, "resume text"
        )

    def test_upload_resume_wraps_db_error(self):
        mock_repo = MagicMock()
        mock_repo.add_resume.side_effect = psycopg.Error("connection lost")
        service = resume_service.ResumeService(mock_repo, MagicMock())

        with pytest.raises(ResumeUploadError):
            service.upload_resume(1, "fake_resume.pdf", b"%PDF", "text")

    def test_get_resumes_maps_rows_to_models(self):
        mock_repo = MagicMock()
        mock_repo.get_resumes.return_value = [
            (1, "resume_a.pdf", UPLOADED_ON),
            (2, "resume_b.pdf", UPLOADED_ON),
        ]
        service = resume_service.ResumeService(mock_repo, MagicMock())

        resumes = service.get_resumes(1)

        assert resumes == [
            Resume(resume_id=1, file_name="resume_a.pdf", upload_date=UPLOADED_ON),
            Resume(resume_id=2, file_name="resume_b.pdf", upload_date=UPLOADED_ON),
        ]
        mock_repo.get_resumes.assert_called_once_with(1)

    def test_get_resumes_no_resumes_returns_empty_list(self):
        mock_repo = MagicMock()
        mock_repo.get_resumes.return_value = []
        service = resume_service.ResumeService(mock_repo, MagicMock())

        assert service.get_resumes(1) == []

    def test_get_resumes_wraps_db_error(self):
        mock_repo = MagicMock()
        mock_repo.get_resumes.side_effect = psycopg.Error("connection lost")
        service = resume_service.ResumeService(mock_repo, MagicMock())

        with pytest.raises(ResumeAccessError):
            service.get_resumes(1)

    def test_get_resume_by_id_maps_row_to_model(self):
        mock_repo = MagicMock()
        mock_repo.get_resume_by_id.return_value = (5, "resume.pdf", UPLOADED_ON)
        service = resume_service.ResumeService(mock_repo, MagicMock())

        resume = service.get_resume_by_id(1, 5)

        assert resume == Resume(
            resume_id=5, file_name="resume.pdf", upload_date=UPLOADED_ON
        )
        mock_repo.get_resume_by_id.assert_called_once_with(1, 5)

    @pytest.mark.parametrize(
        "error", [FileNotFoundError(), psycopg.Error("connection lost")]
    )
    def test_get_resume_by_id_wraps_errors(self, error):
        mock_repo = MagicMock()
        mock_repo.get_resume_by_id.side_effect = error
        service = resume_service.ResumeService(mock_repo, MagicMock())

        with pytest.raises(ResumeAccessError):
            service.get_resume_by_id(1, 67)

    @pytest.mark.parametrize("repo_result", [True, False])
    def test_delete_resume_returns_repo_result(self, repo_result):
        mock_repo = MagicMock()
        mock_repo.delete_resume.return_value = repo_result
        service = resume_service.ResumeService(mock_repo, MagicMock())

        assert service.delete_resume(1, 5) is repo_result
        mock_repo.delete_resume.assert_called_once_with(1, 5)

    def test_delete_resume_wraps_db_error(self):
        mock_repo = MagicMock()
        mock_repo.delete_resume.side_effect = psycopg.Error("connection lost")
        service = resume_service.ResumeService(mock_repo, MagicMock())

        with pytest.raises(ResumeAccessError):
            service.delete_resume(1, 5)

    def test_get_resume_content_returns_bytes(self):
        mock_repo = MagicMock()
        mock_repo.get_resume_content.return_value = b"%PDF"
        service = resume_service.ResumeService(mock_repo, MagicMock())

        assert service.get_resume_content(1, 5) == b"%PDF"

    @pytest.mark.parametrize(
        ("error", "expected"),
        [
            (FileNotFoundError(), ResumeNotFoundError),
            (psycopg.Error("connection lost"), ResumeAccessError),
        ],
    )
    def test_get_resume_content_wraps_errors(self, error, expected):
        mock_repo = MagicMock()
        mock_repo.get_resume_content.side_effect = error
        service = resume_service.ResumeService(mock_repo, MagicMock())

        with pytest.raises(expected):
            service.get_resume_content(1, 67)

    def test_analyze_resume_sends_pdf_text_to_llm(self):
        mock_repo = MagicMock()
        mock_repo.get_resume_content.return_value = create_fake_resume()
        mock_llm = MagicMock()
        mock_llm.send_prompt.return_value = "analysis"
        service = resume_service.ResumeService(mock_repo, mock_llm)

        assert service.analyze_resume(1, 5, "description") == "analysis"

        resume_text, job_desc = mock_llm.send_prompt.call_args.args
        assert "Hello, World!" in resume_text
        assert job_desc == "description"
        mock_repo.get_resume_content.assert_called_once_with(1, 5)

    def test_analyze_resume_missing_resume_raises(self):
        mock_repo = MagicMock()
        mock_repo.get_resume_content.side_effect = FileNotFoundError()
        mock_llm = MagicMock()
        service = resume_service.ResumeService(mock_repo, mock_llm)

        with pytest.raises(ResumeNotFoundError):
            service.analyze_resume(1, 67, "description")
        mock_llm.send_prompt.assert_not_called()


class TestAuthService:
    """Logic only: the repository is a MagicMock, so no database.

    Needs: AuthService, AuthRepository (for MagicMock(spec=AuthRepository)),
    UserAlreadyExistsError, JubiAuthenticationError, and argon2's PasswordHasher
    if you want to verify a hash.
    """

    def test_add_user_stores_hashes_not_plaintext(self):
        # What did the service pass to repo.add_user (check call_args)?
        # - the password argument isn't the plaintext, and PasswordHasher().verify
        #   accepts it
        # - the api key argument isn't the plaintext key the service returned
        #   (it's the SHA-256 of it)

        auth_repo = MagicMock(spec=AuthRepository)
        auth_service = AuthService(auth_repo)
        auth_repo.get_password_hash.return_value = None
        auth_repo.add_user.return_value = (1, datetime.now())

        _, api_key = auth_service.add_user("akli", "password123")

        args = auth_repo.add_user.call_args.args
        assert args[1] != "password123"

        password_hash = PasswordHasher()
        assert password_hash.verify(args[1], "password123")
        assert api_key != args[2]

    def test_add_user_returns_date_and_plaintext_key(self):
        # repo.add_user returns (1, some_datetime) -> service returns
        # (some_datetime, a key starting with "jubi_api_").
        auth_repo = MagicMock(spec=AuthRepository)
        auth_service = AuthService(auth_repo)
        auth_repo.get_password_hash.return_value = None

        date_created = datetime.now()
        auth_repo.add_user.return_value = (1, date_created)

        created_on, api_key = auth_service.add_user("akli", "password123")

        assert created_on == date_created
        assert api_key.startswith("jubi_api_")

    def test_add_user_duplicate_raises(self):
        # repo.get_password_hash returns a hash -> UserAlreadyExistsError,
        # and repo.add_user was never called.
        auth_repo = MagicMock(spec=AuthRepository)
        auth_service = AuthService(auth_repo)
        auth_repo.get_password_hash.return_value = "1i9023u982yqe8ywdbhqy8f"

        with pytest.raises(UserAlreadyExistsError):
            auth_service.add_user("akliamrous", "password123")

        auth_repo.add_user.assert_not_called()

    def test_rotate_key_unknown_user_raises(self):
        # repo.get_user_id_by_username returns None -> JubiAuthenticationError,
        # and nothing was revoked or inserted.
        auth_repo = MagicMock(spec=AuthRepository)
        auth_service = AuthService(auth_repo)
        auth_repo.get_user_id_by_username.return_value = None
        auth_repo.get_password_hash.return_value = None
        auth_repo.add_user.return_value = (1, datetime.now())
        auth_service.add_user("akli", "password123")

        with pytest.raises(JubiAuthenticationError):
            auth_service.rotate_key("akli")

        auth_repo.rotate_keys.assert_not_called()

    def test_rotate_key_revokes_then_inserts(self):
        # The old keys are revoked for that user id, and a new hash is inserted.
        # The value returned is the plaintext key, and what was inserted is its
        # SHA-256 hash.
        # Look at what the repository calls do: are revoke and insert one
        # transaction or two? What would a failure between them leave behind?
        auth_repo = MagicMock(spec=AuthRepository)
        auth_repo.get_password_hash.return_value = None
        auth_repo.add_user.return_value = (1, datetime.now())

        auth_service = AuthService(auth_repo)
        _, first_key = auth_service.add_user("akli", "password123")

        assert first_key.startswith("jubi_api_")

        new_key = auth_service.rotate_key("akli")

        auth_repo.rotate_keys.assert_called_once()

        args = auth_repo.rotate_keys.call_args.args

        assert args[1] != new_key

    def test_rotate_key_works_when_user_has_no_active_key(self):
        # repo.revoke_api_keys returns None (nothing was active) -> rotate_key
        # still inserts a new key and returns the plaintext. This is the
        # recovery path for a user whose keys were all revoked.
        auth_repo = MagicMock(spec=AuthRepository)
        auth_repo.get_password_hash.return_value = None
        auth_repo.add_user.return_value = (1, datetime.now())
        auth_repo.revoke_api_keys.return_value = None

        auth_service = AuthService(auth_repo)
        auth_service.add_user("akli", "password")

        new_key = auth_service.rotate_key("akli")
        auth_repo.rotate_keys.assert_called_once()

        assert new_key.startswith("jubi_api_")

    def test_get_user_by_api_key_looks_up_the_hash(self):
        # The repository is asked for the SHA-256 of the key, never the raw key.
        # Returns the user id the repository found.
        auth_repo = MagicMock(spec=AuthRepository)
        auth_repo.get_password_hash.return_value = None
        auth_repo.add_user.return_value = (1, datetime.now())

        auth_service = AuthService(auth_repo)
        _, api_key = auth_service.add_user("akli", "password")

        auth_service.get_user_by_API_key(api_key)

        args = auth_repo.get_user_by_api_key.call_args.args

        assert args[0] != api_key
        assert not args[0].startswith("jubi_api_")

    def test_get_user_by_api_key_unknown_raises(self):
        # repo.get_user_by_api_key returns None -> JubiAuthenticationError.
        auth_repo = MagicMock(spec=AuthRepository)
        auth_repo.get_password_hash.return_value = None
        auth_repo.add_user.return_value = (1, datetime.now())
        auth_repo.get_user_by_api_key.return_value = None

        auth_service = AuthService(auth_repo)
        _, api_key = auth_service.add_user("akli", "password")

        with pytest.raises(JubiAuthenticationError):
            auth_service.get_user_by_API_key(api_key)
