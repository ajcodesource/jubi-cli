from datetime import UTC, datetime
from pathlib import Path

import click
import requests
from requests import RequestException, Response

from jubi.client import config, controller

SERVER_UNREACHABLE = "[ERROR] Could not connect to the server. Please try again later."

# The server's JobStatus values, plus a short alias the CLI accepts.
STATUS_CHOICES = [
    "applied",
    "rejected",
    "interview",
    "ghosted",
    "withdrawn",
    "oa",
    "offer",
]
STATUS_ALIASES = {"oa": "online assessment"}


def _normalize_status(status: str) -> str:
    return STATUS_ALIASES.get(status.lower(), status.lower())


def _check(res: Response) -> None:
    """Exit with a hint to log in again if the API rejected our key."""
    if res.status_code == 401:
        raise click.ClickException("Your API key was rejected. Run `jubi login`.")


def _error_message(res: Response) -> str:
    """Pull a readable error out of a failed API response."""
    try:
        body = res.json()
    except ValueError:
        return res.text or res.reason
    if not isinstance(body, dict):
        return res.reason
    detail = body.get("message") or body.get("detail")
    # FastAPI's 422 puts a list of validation errors in "detail"
    if isinstance(detail, list) and detail and isinstance(detail[0], dict):
        return str(detail[0].get("msg", res.reason))
    return str(detail or res.reason)


@click.command(name="add", help="Add a new job to be tracked by Jubi")
@click.argument("name", required=False)
@click.argument("company", required=False)
@click.option(
    "--date",
    "-d",
    prompt="Enter the date applied. Default:",
    type=click.DateTime(formats=["%Y-%m-%d"]),
    default=datetime.now(UTC).strftime("%Y-%m-%d"),
)
@click.option(
    "--status",
    "-s",
    prompt="Enter the application status. Default:",
    default="applied",
)
def add(name, company, date, status):
    if name is None:
        name = click.prompt("Enter the job title")
    if company is None:
        company = click.prompt("Enter the company name")

    try:
        res = controller.postJob(name, company, date, _normalize_status(status))
    except RequestException:
        raise click.ClickException(SERVER_UNREACHABLE)

    _check(res)
    if not res.ok:
        raise click.ClickException(f"[ERROR] {_error_message(res)}")

    click.echo(f"{name} at {company} was added to Jubi.")
    if not res.json().get("notification_sent"):
        click.echo("[WARNING] The Discord notification could not be sent.")


@click.command(name="list", help="List all jobs currently being tracked")
@click.option(
    "--status",
    "-s",
    type=click.Choice(STATUS_CHOICES, case_sensitive=False),
    multiple=True,
    help="Filter by Status",
)
def list_jobs(status: tuple):
    try:
        res = controller.getJobs()
    except RequestException:
        raise click.ClickException(SERVER_UNREACHABLE)

    _check(res)

    if not res.ok:
        raise click.ClickException(f"[ERROR] {_error_message(res)}")

    # GET /jobs/ has no status filter, so filtering happens client-side
    wanted = {_normalize_status(s) for s in status}
    jobs = [
        (job_id, job)
        for job_id, job in res.json()
        if not wanted or job["status"] in wanted
    ]

    if not jobs:
        click.echo("No applications found")
        return

    click.echo("----Applications-----")
    for job_id, job in jobs:
        applied_on = datetime.fromisoformat(job["date_applied"]).date()
        click.echo(
            f"({job_id}) {job['name']} at {job['company']}. "
            f"Applied on: {applied_on} Status: {job['status']}."
        )


@click.command(name="history", help="Retrieves the status history of a job")
@click.argument("job_id", type=int)
def history(job_id):
    try:
        res = controller.getStatusHistory(job_id)
    except RequestException:
        raise click.ClickException(SERVER_UNREACHABLE)

    _check(res)

    if res.status_code == 404:
        raise click.ClickException(f"Job #{job_id} was not found in the tracker")
    elif not res.ok:
        raise click.ClickException(f"[ERROR] {_error_message(res)}")

    status_history = res.json()
    job_name = status_history["job_name"]
    company = status_history["company"]
    changes = status_history["history"]

    click.echo(f"--- Status history for {job_name} at {company} ---")
    for change in changes:
        if change["prev"] == "":
            click.echo(f"[{change['date_change']}] Applied")
        else:
            click.echo(f"[{change['date_change']}] {change['prev']} => {change['new']}")


@click.command(name="delete", help="Remove a job")
@click.argument("job_id", type=int)
def delete(job_id):
    click.confirm("Are you sure you want to delete this job?", abort=True)
    try:
        res = controller.deleteJob(job_id)
    except RequestException:
        raise click.ClickException(SERVER_UNREACHABLE)

    _check(res)
    if res.status_code == 404:
        raise click.ClickException(f"Job #{job_id} was not found in the tracker")
    elif not res.ok:
        raise click.ClickException(
            f"[ERROR] Could not delete Job #{job_id}: {_error_message(res)}"
        )
    else:
        click.echo(f"Job #{job_id} was successfully deleted!")


@click.command(name="update", help="Update job status")
@click.argument("job_id", type=int)
@click.option("--status", "-s", required=True, help="The new status of the application")
def update(job_id, status):
    try:
        res = controller.updateJob(job_id, status)
    except RequestException:
        raise click.ClickException(SERVER_UNREACHABLE)

    _check(res)
    if res.status_code == 404:
        raise click.ClickException(f"Job #{job_id} was not found in the tracker")
    elif res.status_code == 400:
        raise click.ClickException(f"[ERROR] '{status}' is not a valid status")
    elif not res.ok:
        raise click.ClickException(
            f"[ERROR] Could not update Job #{job_id}: {_error_message(res)}"
        )
    else:
        click.echo(f"Job #{job_id}'s status was successfully updated to {status}")


@click.command(name="analyze", help="Analyze your resume against a job description")
@click.argument(
    "job_file", type=click.Path(exists=True, dir_okay=False, path_type=Path)
)
@click.option("--resume-id", "-i", required=False, help="Resume ID")
def analyze(job_file, resume_id):
    try:
        click.echo(f"Generating your analysis for {Path(job_file).name}")
        res = controller.getAnalysis(resume_id, job_file)
    except RequestException:
        raise click.ClickException(SERVER_UNREACHABLE)

    _check(res)
    if not res.ok:
        if res.status_code == 404:
            raise click.ClickException(
                "[ERROR] There are no resumes in Jubi to analyze"
            )
        elif res.status_code == 500:
            raise click.ClickException("[ERROR] Something went wrong. Try again later.")
        else:
            raise click.ClickException(f"[ERROR] {_error_message(res)}")
    else:
        if res.json()["notification_sent"] == True:
            click.echo("Your analysis has been sent to Discord.")
        else:
            click.echo(
                "Your analysis was successful but we were unable to reach Discord"
            )
            click.echo("---Analysis---")
            click.echo(res.json()["response"])


@click.command(name="upload", help="Upload a resume to Jubi")
@click.argument(
    "resume_file", type=click.Path(exists=True, dir_okay=False, path_type=Path)
)
def upload(resume_file):
    try:
        res = controller.uploadResume(resume_file)
    except RequestException:
        raise click.ClickException(SERVER_UNREACHABLE)

    _check(res)
    if not res.ok:
        raise click.ClickException(f"[ERROR] {_error_message(res)}")
    else:
        click.echo("Your resume was successfully uploaded to Jubi")


@click.command(name="resumes", help="List resumes")
def resumes():
    try:
        res = controller.getResumes()
    except RequestException:
        raise click.ClickException(SERVER_UNREACHABLE)

    _check(res)

    if res.status_code == 404:
        raise click.ClickException("No resumes were found")

    if not res.ok:
        raise click.ClickException(f"[ERROR] {_error_message(res)}")

    else:
        click.echo("---Resumes---")
        list_resumes = res.json()["resumes"]
        for resume in list_resumes:
            click.echo(
                f"({resume['resume_id']}) {resume['file_name']} {resume['upload_date']}"
            )


@click.command(name="login", help="Save the API URL and your API key")
def login():
    current = config.load()
    url = click.prompt("Please enter Jubi URL", default=current["api_url"])
    key = click.prompt(
        "Plese enter your API key (Contact an admin to grant you one)",
        hide_input=True,
        show_default=False,
        default=current["api_key"],
    )

    try:
        res = requests.get(f"{url}/jobs/", headers={"X-API-Key": key}, timeout=10)

        if res.status_code == 401:
            raise click.ClickException("The API key was rejected.")

        if not res.ok:
            raise click.ClickException(_error_message(res))
        else:
            click.echo("Logged in.")
            config.save(url.rstrip("/"), key)

    except requests.RequestException:
        raise click.ClickException(SERVER_UNREACHABLE)
