"""CLI tests, minimum set: click's CliRunner, with controller functions monkeypatched.

Delete `pytest.skip("TODO")` as you write each test.

Setup notes:
- cmd.py calls `controller.getJobs()` through the module, so
  `monkeypatch.setattr(controller, "getJobs", fake)` is enough.
- Invoke through `jubi.main.cli` (e.g. runner.invoke(cli, ["list"])) so the
  command registration is tested too.
- ClickException -> exit_code 1. Bad or missing argument -> exit_code 2.
  If the exit code surprises you, print result.exception.
"""

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from click.testing import CliRunner
from fpdf import FPDF
from requests import RequestException

from jubi.client import commands, config, controller
from jubi.main import cli

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------



@pytest.fixture
def make_resume():
    # A tiny real PDF with some text in it (fpdf2 is installed).
    def _make_resume(p: Path):
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("helvetica", size=12)
        pdf.cell(text="My resume")
        pdf.output(p)

    return _make_resume


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def make_response():
    # Factory: make_response(status_code, json_body) -> an object with
    # .ok, .status_code, .json(), .text, .reason (a MagicMock works).
    def _make_response(status_code: int, json_body):
        response = MagicMock()
        response.status_code = status_code
        response.json.return_value = json_body
        response.ok = status_code < 400
        return response

    return _make_response


@pytest.fixture
def patch_controller(monkeypatch):
    # Helper: patch_controller("getJobs", returns=resp) or
    # patch_controller("getJobs", raises=RequestException()).
    def _patch_controller(name, returns=None, raises=None):
        fake = MagicMock(return_value=returns, side_effect=raises)
        monkeypatch.setattr(controller, name, fake)
        return fake

    return _patch_controller


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------


class Test_Jobs:
    def test_add(self, runner, patch_controller, make_response):
        # `add SWE Acme -d 2026-01-02 -s applied`, 201 with notification_sent True
        # -> exit 0, "SWE at Acme was added to Jubi."
        fake_response = make_response(
            201,
            {
                "notification_sent": True,
                "success": True,
                "message": "Job successfully added.",
            },
        )

        patch_controller("postJob", returns=fake_response)
        res = runner.invoke(
            cli,
            ["add", "SWE", "West Slug Industries", "-d", "2026-01-02", "-s", "applied"],
        )
        assert res.exit_code == 0
        assert res.stdout == "SWE at West Slug Industries was added to Jubi.\n"

    def test_list(self, runner, patch_controller, make_response):
        # Two jobs -> one line each:
        # "(<id>) <name> at <company>. Applied on: <YYYY-MM-DD> Status: <status>."
        fake_response = make_response(
            201,
            [
                [
                    1,
                    {
                        "name": "Robotics Engineer",
                        "company": "Eggman Empire",
                        "date_applied": "2026-01-02T00:00:00",
                        "status": "applied",
                    },
                ],
                [
                    2,
                    {
                        "name": "Biochemist",
                        "company": "Umbrella Corporation",
                        "date_applied": "2026-01-02T00:00:00",
                        "status": "online assessment",
                    },
                ],
            ],
        )
        expected = (
            "----Applications-----\n"
            "(1) Robotics Engineer at Eggman Empire. Applied on: 2026-01-02 Status: applied.\n"
            "(2) Biochemist at Umbrella Corporation. Applied on: 2026-01-02 Status: online assessment.\n"
        )
        patch_controller("getJobs", returns=fake_response)
        res = runner.invoke(
            cli,
            ["list"],
        )
        assert res.exit_code == 0
        assert res.stdout == expected

        # --status oa maps to the server's "online assessment"
        res = runner.invoke(cli, ["list", "--status", "oa"])
        assert res.exit_code == 0
        assert res.stdout == (
            "----Applications-----\n"
            "(2) Biochemist at Umbrella Corporation. Applied on: 2026-01-02 Status: online assessment.\n"
        )

    def test_post_job_sends_plain_json(self, monkeypatch):
        # postJob sends a dict the server's Job model accepts: date_applied as ISO 8601
        fake_request = MagicMock()
        monkeypatch.setattr(controller, "_request", fake_request)

        controller.postJob("SWE", "Acme", datetime(2026, 1, 2), "applied")

        fake_request.assert_called_once_with(
            "POST",
            "/jobs/",
            json={
                "name": "SWE",
                "company": "Acme",
                "date_applied": "2026-01-02T00:00:00",
                "status": "applied",
            },
        )

    def test_history_output(self, runner, patch_controller, make_response):
        # Three entries -> exactly:
        #   "--- Status history for <job> at <company> ---"
        #   "[<date>] Applied"               (prev == "")
        #   "[<date>] applied => interview"
        #   "[<date>] interview => offer"
        # Input: job "Software Engineer" at "West Slug Industries", with changes on
        # 2026-01-02 (prev ""), 2026-01-09 (applied -> interview), 2026-01-20 (interview -> offer).
        expected = (
            "--- Status history for Software Engineer at West Slug Industries ---\n"
            "[2026-01-02] Applied\n"
            "[2026-01-09] applied => interview\n"
            "[2026-01-20] interview => offer\n"
        )

        fake_response = make_response(
            201,
            {
                "job_name": "Software Engineer",
                "company": "West Slug Industries",
                "history": [
                    {
                        "date_change": datetime(2026, 1, 2).date(),
                        "prev": "",
                        "new": "applied",
                    },
                    {
                        "date_change": datetime(2026, 1, 9).date(),
                        "prev": "applied",
                        "new": "interview",
                    },
                    {
                        "date_change": datetime(2026, 1, 20).date(),
                        "prev": "interview",
                        "new": "offer",
                    },
                ],
            },
        )
        patch_controller("getStatusHistory", fake_response)

        res = runner.invoke(cli, ["history", "1"])
        assert res.stdout == expected
        assert res.exit_code == 0

    def test_history_unknown_job(self, runner, patch_controller, make_response):
        # 404 -> exit 1, "Job #<id> was not found in the tracker"
        # Input: `history 7`. A ClickException prints "Error: <message>" to stderr,
        # so assert on res.stderr (or res.output, which has both streams), not res.stdout.
        expected = "Error: Job #7 was not found in the tracker\n"
        fake_response = make_response(404, "Job not found")
        patch_controller("getStatusHistory", returns=fake_response)
        res = runner.invoke(cli, ["history", "7"])
        assert res.exit_code == 1
        assert res.output == expected

    def test_delete(self, runner, patch_controller, make_response):
        # input="y\n", 200 -> "Job #<id> was successfully deleted!"
        # Input: `delete 3` with input="y\n". The runner echoes the typed answer
        # after the prompt, so it appears in the output.
        expected = (
            "Are you sure you want to delete this job? [y/N]: y\n"
            "Job #3 was successfully deleted!\n"
        )
        fake_response = make_response(200, {"job_id": 3, "deleted": True})
        patch_controller("deleteJob", returns=fake_response)
        res = runner.invoke(cli, ["delete", "3"], input="y\n")
        assert res.exit_code == 0
        assert res.output == expected

    def test_server_unreachable(self, runner, patch_controller):
        # getJobs raises RequestException -> exit 1 with the "Could not connect"
        # message. Every command handles this the same way, so one test is enough.
        # Goes to stderr again. SERVER_UNREACHABLE already contains "[ERROR]".
        expected = (
            "Error: [ERROR] Could not connect to the server. Please try again later.\n"
        )
        patch_controller("getJobs", raises=RequestException)
        res = runner.invoke(cli, ["list"])
        assert res.exit_code == 1
        assert res.output == expected


# ---------------------------------------------------------------------------
# Resume
# ---------------------------------------------------------------------------


class Test_Resume:
    def test_upload(
        self, runner, patch_controller, make_response, tmp_path, make_resume
    ):
        # Existing file, 200 -> "Your resume was successfully uploaded to Jubi"
        expected = "Your resume was successfully uploaded to Jubi\n"
        fake_response = make_response(
            200, {"success": True, "message": "Resume successfully uploaded"}
        )
        patch_controller("uploadResume", returns=fake_response)
        resume = f"{tmp_path / 'resume.pdf'}"
        make_resume(resume)
        res = runner.invoke(cli, ["upload", resume])
        assert res.exit_code == 0
        assert res.output == expected

    def test_resumes(self, runner, patch_controller, make_response):
        # 200 with two resumes as plain JSON dicts -> "---Resumes---" then one
        # "(<id>) <file_name> <upload_date>" line each.
        # Input: {"resumes": [{"resume_id": 1, "file_name": "resume.pdf", "upload_date": "2026-01-02T09:30:00"},
        #                     {"resume_id": 2, "file_name": "resume_v2.pdf", "upload_date": "2026-01-09T14:00:00"}]}
        # The date is printed as the string you put in. Expect this to fail until
        # `resumes` stops using resume.resume_id on dicts (TODO_SHIP section 1).
        expected = (
            "---Resumes---\n"
            "(1) resume.pdf 2026-01-02T09:30:00\n"
            "(2) resume_v2.pdf 2026-01-09T14:00:00\n"
        )
        fake_response = make_response(
            200,
            {
                "resumes": [
                    {
                        "resume_id": 1,
                        "file_name": "resume.pdf",
                        "upload_date": "2026-01-02T09:30:00",
                    },
                    {
                        "resume_id": 2,
                        "file_name": "resume_v2.pdf",
                        "upload_date": "2026-01-09T14:00:00",
                    },
                ]
            },
        )

        patch_controller("getResumes", returns=fake_response)
        res = runner.invoke(
            cli,
            ["resumes"],
        )
        assert res.exit_code == 0
        assert res.stdout == expected

    def test_analyze(self, runner, patch_controller, make_response, tmp_path):
        # Job description file in tmp_path, 200 with notification_sent True
        # -> "Your analysis has been sent to Discord."
        # Input: write the job description to tmp_path / "job.txt", run `analyze <that path>`.
        # The command echoes "Generating..." before it calls the controller.
        expected = (
            "Generating your analysis for job.txt\n"
            "Your analysis has been sent to Discord.\n"
        )
        fake_response = make_response(
            200, {"notification_sent": True, "response": "LLM response"}
        )
        patch_controller("getAnalysis", returns=fake_response)
        desc = f"{tmp_path / 'job.txt'}"
        Path(desc).write_text("job description")
        res = runner.invoke(cli, ["analyze", desc])
        assert res.stderr == ""
        assert res.exit_code == 0
        assert res.output == expected


# ---------------------------------------------------------------------------
# Auth (write these during auth step 8)
# ---------------------------------------------------------------------------


class Test_Login:
    def test_login_saves_config(self, runner, monkeypatch, tmp_path, make_response):
        # Point the config path at tmp_path, run `login` with input=URL + key.
        # The config file has both values and its permissions are 0o600.


        monkeypatch.setattr(commands.requests, "get", lambda *a, **kw: make_response(200, []))
        monkeypatch.setattr(config, "config_file", lambda: tmp_path / "config.json")
        monkeypatch.delenv("JUBI_API_URL", raising=False)
        monkeypatch.delenv("JUBI_API_KEY", raising=False)
        url = "http://127.0.0.1:8000"
        key = "jubi_api_key_5urus8ei39u5u5"
        res = runner.invoke(cli, ["login"], input=f"{url}\n{key}\n")
        
        cfg = json.loads((tmp_path / "config.json").read_text())
        assert res.exit_code == 0
        assert res.stderr == ""
        assert cfg.get("api_key") == key
        assert cfg.get("api_url") == url
        assert (tmp_path / "config.json").stat().st_mode & 0o777 == 0o600

    def test_401_says_run_login(self, runner, patch_controller, make_response, monkeypatch):
        # Any command getting a 401 -> exit 1, output mentions `jubi login`.
        # This is the message planned in TODO_SHIP step 7. Match it to whatever
        # you actually write. Goes to stderr.
        # expected = "Error: Your API key was rejected. Run `jubi login`.\n"
        fake_response = make_response(401, {})
                    
        patch_controller("getJobs", returns=fake_response)
        res = runner.invoke(cli,["list"])
        assert res.exit_code == 1
        assert "Run `jubi login`" in res.stderr


        


# ---------------------------------------------------------------------------
# Client/server boundary (TODO_SHIP section 2, step 9)
# ---------------------------------------------------------------------------


def test_client_imports_no_server_code():
    # A fresh interpreter, so modules imported by other tests don't count.
    code = (
        "import sys, jubi.main; "
        "leaked = [m for m in sys.modules "
        "if m.startswith(('jubi.api', 'jubi.exceptions'))]; "
        "assert not leaked, leaked"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
