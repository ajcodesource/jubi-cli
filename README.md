# 💼 Jubi
![Workflow Status](https://github.com/ajcodesource/jubi-cli/actions/workflows/ci.yml/badge.svg)


Jubi is a CLI tool that allows you to keep track of your job applications and resumes right in the terminal!

## Why I made Jubi
Most new grads looking for jobs in the tech industry know just how confusing, time-consuming, and downright demoralizing the search process is. You send your resume into a blackbox and either never hear back or get a rejection email a few weeks later. Sometimes, you apply for hundreds of jobs and you lose track of your applications because everything uses a different Applicant Tracking System.

I wanted to make a tool that lives where almost every developer works, the terminal, that allows job seekers to easily keep track of their applications, resume versions, status histories and even get feedback on their experience through AI integration.

I used AI for planning, test outlines, Docker and CI setup, and some debugging, which also gave me experience in agentic coding workflows.


## System Design

![Jubi Architectural Diagram](docs/img/Jubi.png)

## Usage Instructions
Jubi has two parts: a server (an API and a Postgres database) that runs in Docker, and the `jubi` command that talks to it. Both run on your own machine.

You'll need:
- [Git](https://git-scm.com/downloads)
- [Docker](https://docs.docker.com/get-started/get-docker/), installed and running
- [uv](https://docs.astral.sh/uv/getting-started/installation/), which also installs the right Python version for you

### 1. Start the server

```bash
git clone https://github.com/ajcodesource/jubi-cli.git
cd jubi-cli
cp .env.example .env
docker compose up -d --build
```

You don't have to edit `.env` to track jobs and store resumes. To turn on AI analysis and Discord notifications, see [Optional features](#optional-features).

### 2. Create your account

```bash
docker compose exec api jubi-admin create-user
```

Choose a username and password, then copy the API key it prints. The key is only shown once.

### 3. Install the CLI

```bash
uv tool install git+https://github.com/ajcodesource/jubi-cli
```

If your terminal can't find `jubi` afterwards, run `uv tool update-shell` and open a new terminal.

### 4. Log in

```bash
jubi login
```

Press Enter to accept the default URL, then paste your API key. The key stays hidden when you paste it.

### 5. Add your first job

```bash
jubi add "Software Engineer - Bioinformatics" "Umbrella Corporation"
jubi list
```

Jubi asks for the date and status. Press Enter to accept the defaults.

### Commands

| Command | What it does |
|---|---|
| `jubi add "Robotics Engineer" "Eggman Empire Robotics Division"` | Track a new application |
| `jubi list` | List your applications |
| `jubi list --status interview` | List only the applications with that status |
| `jubi update 1 --status interview` | Change the status of job 1 |
| `jubi history 1` | Show every status change for job 1 |
| `jubi delete 1` | Delete job 1 |
| `jubi upload resume.pdf` | Upload a resume (PDF, up to 2 MB) |
| `jubi resumes` | List your resumes |
| `jubi analyze job.txt` | Compare your newest resume to a job description saved as a text file |
| `jubi analyze job.txt --resume-id 2` | Do the same with a specific resume |

The statuses are `applied`, `online assessment`, `interview`, `offer`, `rejected`, `ghosted` and `withdrawn`. Put quotes around `"online assessment"` when you use it with `jubi update`. For `jubi list --status`, use the short form, `oa`.

### Optional features

Both are set in the `.env` file you created in step 1:

- **AI resume analysis:** set `GEMINI_API` to a [Gemini API key](https://aistudio.google.com/apikey). `jubi analyze` sends your resume and the job description to Google's Gemini API.
- **Discord notifications:** set `WEBHOOK` to a [Discord webhook URL](https://support.discord.com/hc/en-us/articles/228383668-Intro-to-Webhooks). Until you do, `jubi add` still saves the job and warns you that the notification wasn't sent.

You can ignore `DATABASE` and `TESTDATABASE`, because Docker sets up the database for you.

Restart the server to apply your changes:

```bash
docker compose up -d
```

### Stopping and removing Jubi

Run the `docker` commands from the `jubi-cli` folder.

Stop the server and keep your data:

```bash
docker compose down
```

Stop the server and **permanently delete** your jobs and resumes:

```bash
docker compose down -v
```

Remove the CLI:

```bash
uv tool uninstall jubi
```

(c) Akli Amrous
