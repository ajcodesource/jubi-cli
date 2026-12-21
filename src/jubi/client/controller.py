"""HTTP calls to the Jubi API. Every request goes through _request().

The client talks to the server only over HTTP: it imports no server code
(guarded by test_client_imports_no_server_code in test_commands.py).
"""

from datetime import datetime
from pathlib import Path

import click
import requests as req

from jubi.client import config

DEFAULT_TIMEOUT = 10
ANALYZE_TIMEOUT = 120  # Gemini still runs inside the request


def _request(method: str, path: str, **kwargs) -> req.Response:
    """Send one authenticated request to the API.

    TODO 1: cfg = config.load()
    TODO 2: if there's no api_key, raise click.ClickException("Run `jubi login` first")
    TODO 3: build the URL from cfg["api_url"] + path (watch the slashes)
    TODO 4: add the X-API-Key header, without dropping headers the caller passed in
    TODO 5: set a default timeout unless the caller gave one (kwargs.setdefault)
    TODO 6: return req.request(method, url, **kwargs)
    """
    cfg = config.load()

    if cfg.get("api_key") is None:
        raise click.ClickException(
            "Your API key has not be configured. Run `jubi login` first"
        )

    api_url = cfg.get("api_url")
    if api_url is None:
        raise click.ClickException(
            "Your configuration file has been corrupted! Run `jubi login` to reset it"
        )

    req_url = f"{api_url.rstrip('/')}/{path.lstrip('/')}"
    headers = {**kwargs.get("headers", {}), "X-API-Key": cfg["api_key"]}
    kwargs["headers"] = headers
    kwargs.setdefault("timeout", DEFAULT_TIMEOUT)

    response = req.request(method, req_url, **kwargs)

    return response


# Starting point, the rest follow the same shape.
def getJobs() -> req.Response:
    return _request("GET", "/jobs/")


def postJob(name: str, company: str, date: datetime, status: str) -> req.Response:
    # Plain dict; the server validates. JSON has no datetime type, so send ISO 8601.
    job = {
        "name": name,
        "company": company,
        "date_applied": date.isoformat(),
        "status": status,
    }
    return _request("POST", "/jobs/", json=job)


def getStatusHistory(job_id: int) -> req.Response:
    # TODO: GET /jobs/history/ with params={"job_id": job_id} (let requests build the query)
    param = {"job_id": job_id}
    return _request("GET", "/jobs/history/", params=param)


def deleteJob(job_id: int) -> req.Response:
    # TODO: DELETE /jobs/ with params
    param = {"job_id": job_id}
    return _request("DELETE", "/jobs/", params=param)


def updateJob(job_id: int, new_status: str) -> req.Response:
    # TODO: PATCH /jobs/ with params job_id and new_status
    param = {"job_id": job_id, "new_status": new_status}
    return _request("PATCH", "/jobs/", params=param)


def getResumes() -> req.Response:
    # TODO: GET /resume/
    return _request("GET", "/resume/")


def uploadResume(resume: Path) -> req.Response:
    # TODO: open the file in "rb", send files={"resume": ...} (field name must be `resume`)
    with open(resume, "rb") as resume_bytes:
        resume_file = {"resume": resume_bytes}
        return _request("POST", "/resume/", files=resume_file)


def getAnalysis(resume_id: int | None, job_desc: Path) -> req.Response:
    # TODO: payload dict {"job_description": ..., "resume_id": ...} (no ResumeAnalysisRequest)
    # TODO: POST /resume/analyze with timeout=ANALYZE_TIMEOUT
    payload = {"job_description": job_desc.read_text(), "resume_id": resume_id}
    return _request("POST", "/resume/analyze", json=payload, timeout=ANALYZE_TIMEOUT)
