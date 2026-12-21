"""API tests, minimum set: TestClient + app.dependency_overrides, fake services, no database.

Delete `pytest.skip("TODO")` as you write each test.

Setup notes:
- Remove `autouse=True` from `use_database` in conftest.py first, or every test
  here will try to connect to Postgres.
- Use `TestClient(app)` WITHOUT `with`. The `with` form runs the lifespan, which
  connects to the real database and runs migrations.
- After auth step 1, `get_user_id` is renamed `get_current_user`. Update the
  import and the override key.
"""

from datetime import datetime
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF
from psycopg_pool import ConnectionPool, PoolTimeout

from jubi.api.api import app
from jubi.api.core.models.job import Job, JobStatus
from jubi.api.core.models.resume_analysis import ResumeAnalysisRequest
from jubi.api.core.services.auth_service import AuthService
from jubi.api.core.services.job_service import JobService
from jubi.api.core.services.notification_service import NotificationService
from jubi.api.core.services.resume_service import ResumeService
from jubi.api.dependencies import (
    get_auth_service,
    get_current_user,
    get_job_service,
    get_notification_service,
    get_pool,
    get_resume_service,
)
from jubi.api.exception_handlers import SERVER_ERROR_DETAIL
from jubi.exceptions.exceptions import (
    JobRetrievalError,
    JobValidationError,
    JubiAuthenticationError,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def fake_job_service():
    # Stand-in for JobService: get_all_jobs, get_status_history, add_job,
    # delete_job_from_db, update_status. Each test needs to set what a method
    # returns or make it raise. A MagicMock does both in one line each.
    return MagicMock(spec=JobService)


@pytest.fixture
def fake_resume_service():
    # upload_resume, get_resumes, analyze_resume
    return MagicMock(spec=ResumeService)


@pytest.fixture
def fake_notification_service():
    # send_add_notification, send_analysis_notification
    return MagicMock(spec=NotificationService)


@pytest.fixture
def fixed_user_id():
    return 1


@pytest.fixture
def fake_auth_service():
    auth = MagicMock(spec=AuthService)

    def authenticate(api_key):
        if api_key == "JUBI_API_KEY_REAL":
            return 1
        raise JubiAuthenticationError

    auth.get_user_by_API_key.side_effect = authenticate
    return auth


@pytest.fixture
def fake_pool():
    # Stand-in for the ConnectionPool that lifespan would create. A MagicMock
    # works as a context manager, so `with pool.connection(...) as conn:` and
    # `conn.execute(...)` succeed. Set connection.side_effect to simulate a
    # database that's down.
    return MagicMock(spec=ConnectionPool)


@pytest.fixture
def client(
    fake_job_service,
    fake_resume_service,
    fake_notification_service,
    fixed_user_id,
    fake_pool,
):
    # Set app.dependency_overrides for the job, resume and notification services,
    # and override get_user_id to return a fixed id (e.g. 1).
    # Yield TestClient(app), then app.dependency_overrides.clear().
    app.dependency_overrides[get_pool] = lambda: fake_pool
    app.dependency_overrides[get_job_service] = lambda: fake_job_service
    app.dependency_overrides[get_resume_service] = lambda: fake_resume_service
    app.dependency_overrides[get_notification_service] = lambda: (
        fake_notification_service
    )
    app.dependency_overrides[get_current_user] = lambda: fixed_user_id
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def auth_client(
    fake_job_service, fake_resume_service, fake_notification_service, fake_auth_service
):
    app.dependency_overrides[get_job_service] = lambda: fake_job_service
    app.dependency_overrides[get_resume_service] = lambda: fake_resume_service
    app.dependency_overrides[get_notification_service] = lambda: (
        fake_notification_service
    )
    app.dependency_overrides[get_auth_service] = lambda: fake_auth_service
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def small_pdf_bytes() -> bytes:
    # A tiny real PDF with some text in it (fpdf2 is installed).
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=12)
    pdf.cell(text="My resume")
    return bytes(pdf.output())


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


class Test_Health:
    def test_health_ok(self, client):
        # GET /health -> 200, body["status"] == "ok"
        res = client.get("/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"

    def test_health_db_unavailable(self, client, fake_pool):
        # No connection within the timeout (database down) -> 503, not 500.
        fake_pool.connection.side_effect = PoolTimeout("no connection")
        res = client.get("/health")
        assert res.status_code == 503


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------


class Test_Jobs:
    def test_list_jobs(self, client, fake_job_service):
        # Service returns two rows -> 200, two entries with name/company/status.
        first_job = (
            1,
            "Software Engineer",
            "West Slug Industries",
            datetime.now(),
            JobStatus.APPLIED,
        )
        second_job = (
            2,
            "Robotics Engineer",
            "Eggman Empire",
            datetime.now(),
            JobStatus.APPLIED,
        )
        fake_job_service.get_all_jobs.return_value = [first_job, second_job]
        res = client.get("/jobs/")
        assert res.status_code == 200
        assert len(res.json()) == 2

    def test_add_job(self, client, fake_job_service):
        # Valid body -> 201, success True, and the service's add_job was called.
        job = (
            1,
            "Software Engineer",
            "West Slug Industries",
            datetime.now(),
            JobStatus.APPLIED,
        )
        request = Job(name=job[1], company=job[2], date_applied=job[3], status=job[4])
        fake_job_service.add_job.return_value = 1
        res = client.post("/jobs/", json=request.model_dump(mode="json"))
        assert res.status_code == 201
        fake_job_service.add_job.assert_called_once()

    def test_delete_unknown_job_404(self, client, fake_job_service):
        # Service returns 0 -> 404.
        fake_job_service.delete_job_from_db.return_value = 0
        res = client.delete(f"/jobs?job_id={67}")
        assert res.status_code == 404

    def test_update_invalid_status_400(self, client, fake_job_service):
        # Service raises JobValidationError -> 400. (The CLI relies on 400.)
        fake_job_service.update_status.side_effect = JobValidationError("Bad Update")
        fake_job_service.delete_job_from_db.return_value = 0
        res = client.patch(f"/jobs?job_id={1}&new_status=applied")
        assert res.status_code == 400

    def test_history(self, client, fake_job_service):
        # Rows for one job -> 200 with job_name, company, and history entries
        # with date_change / prev / new.
        status_row_1 = (
            "Software Engineer",
            "West Slug Industries",
            "",
            JobStatus.APPLIED,
            datetime.now(),
        )
        status_row_2 = (
            "Software Engineer",
            "West Slug Industries",
            JobStatus.APPLIED,
            JobStatus.REJECTED,
            datetime.now(),
        )
        status_history = [status_row_1, status_row_2]

        fake_job_service.get_status_history.return_value = status_history

        res = client.get(f"/jobs/history?job_id={1}")
        assert res.status_code == 200
        assert res.json()["job_name"] == "Software Engineer"
        assert res.json()["company"] == "West Slug Industries"
        assert len(res.json()["history"]) == 2

    def test_history_unknown_job_404(self, client, fake_job_service):
        # Service returns [] -> 404.
        fake_job_service.get_status_history.return_value = []
        res = client.get(f"/jobs/history?job_id={1}")
        assert res.status_code == 404

    def test_server_error_500(self, client, fake_job_service):
        # Service raises JobRetrievalError on GET /jobs/ -> 500 with
        # SERVER_ERROR_DETAIL, and the exception's own text isn't in the body.
        # This one test covers the server-error handler for every route.
        fake_job_service.get_all_jobs.side_effect = JobRetrievalError("Bad Request")
        res = client.get("/jobs")
        assert res.status_code == 500
        assert res.json()["detail"] == SERVER_ERROR_DETAIL


# ---------------------------------------------------------------------------
# Resume
# ---------------------------------------------------------------------------


class Test_Resume:
    def test_upload_pdf(self, client, fake_resume_service, small_pdf_bytes):
        # Upload under the form field "resume" -> 200.
        # Check upload_resume got the file name you sent (e.g. "resume.pdf").
        resume = {"resume": ("resume.pdf", small_pdf_bytes, "application/pdf")}
        res = client.post("/resume", files=resume)
        fake_resume_service.upload_resume.assert_called_once()
        user_id, filename, file_bytes, resume_text = (
            fake_resume_service.upload_resume.call_args[0]
        )

        assert user_id == 1
        assert filename == "resume.pdf"
        assert file_bytes == small_pdf_bytes
        assert resume_text == "My resume"
        assert res.status_code == 200

    def test_upload_non_pdf_400(self, client):
        # b"hello" uploaded as resume.pdf -> 400.
        non_resume = {"resume": b"hello"}
        res = client.post("/resume", files=non_resume)
        assert res.status_code == 400

    def test_analyze(self, client, fake_resume_service, fake_notification_service):
        # {"job_description": "...", "resume_id": 1} -> 200 with response and
        # notification_sent True.
        req = ResumeAnalysisRequest(job_description="fake description", resume_id=1)
        fake_resume_service.analyze_resume.return_value = "LLM response"

        res = client.post("/resume/analyze", json=req.model_dump(mode="json"))

        assert res.status_code == 200
        assert res.json()["notification_sent"] == True
        assert res.json()["response"] == "LLM response"
        fake_notification_service.send_analysis_notification.assert_called_once()


# ---------------------------------------------------------------------------
# Auth (write these during auth step 8)
# For these, do NOT override get_user_id/get_current_user. Override
# get_auth_service with a fake whose get_user_by_API_key accepts one key and
# raises JubiAuthenticationError for anything else.
# ---------------------------------------------------------------------------


class Test_Auth:
    def test_missing_key_401(self, auth_client):
        # GET /jobs/ with no X-API-Key header -> 401.
        res = auth_client.get("/jobs/")
        assert res.status_code == 401

    def test_wrong_key_401(self, auth_client):
        # GET /jobs/ with X-API-Key: wrong -> 401.
        res = auth_client.get("/jobs/", headers={"X-API-Key": "bad_api_key"})
        assert res.status_code == 401
