from pathlib import Path

import requests as req

from jubi.api.core.models.job import Job
from jubi.api.core.models.resume_analysis import ResumeAnalysisRequest
from jubi.exceptions.exceptions import JobValidationError


def getAnalysis(resume_id: int | None, job_desc: Path):
    description = job_desc.read_text()
    rereq = ResumeAnalysisRequest(job_description=description, resume_id=resume_id)
    payload = rereq.model_dump(mode="json")
    res = req.post("http://127.0.0.1:8000/resume/analyze", json=payload)
    return res


def postJob(name, company, date, status):
    normalized_job_status = Job.convert(status)
    if normalized_job_status is None:
        raise JobValidationError("Status Invalid")

    validated_model = Job(
        name=name, company=company, date_applied=date, status=normalized_job_status
    )

    payload = validated_model.model_dump(mode="json")
    res = req.post("http://127.0.0.1:8000/jobs/", json=payload)
    return res


def getJobs():
    res = req.get("http://127.0.0.1:8000/jobs/")

    return res


def getStatusHistory(job_id: int):
    res = req.get(f"http://127.0.0.1:8000/jobs/history/?job_id={job_id}")
    return res


def deleteJob(job_id: int):
    res = req.delete(f"http://127.0.0.1:8000/jobs/?job_id={job_id}")
    return res


def updateJob(job_id: int, new_status: str):
    res = req.patch(
        f"http://127.0.0.1:8000/jobs/?job_id={job_id}&new_status={new_status}"
    )
    return res


def getResumes():
    res = req.get("http://127.0.0.1:8000/resume/")
    return res


def uploadResume(resume: Path):
    with open(resume, "rb") as resume_bytes:
        resume_file = {"resume": resume_bytes}
        res = req.post("http://127.0.0.1:8000/resume/", files=resume_file)
        return res
