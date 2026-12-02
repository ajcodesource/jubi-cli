# Jubi: Project Context for LLM Assistants

> Snapshot as of 2026-11-28 (commit `64ea2c5`, branch `main`). Paste this whole file into a new LLM conversation so it starts with full context. Where this file and the code disagree, trust the code.

---

## 1. What Jubi is

Jubi is a **job-application tracker** with a **command-line interface**. The developer uses it during their own job search to:

- Track applications (title, company, date applied, status) and see how each one's status changed over time.
- Upload a resume (PDF) and have **Google Gemini** compare it with a job description. Gemini returns a match percentage, an apply/don't-apply flag and a written critique.
- Get **Discord webhook** notifications when a job is added and when an analysis finishes.

It is a **client–server** system. The `jubi` CLI is a thin HTTP client. A **FastAPI** server holds the business logic and talks to **PostgreSQL**, the resume store on disk, Gemini and Discord.

**Finish line (from `TODO.md`):** the API runs on Azure, and the CLI on the developer's laptop talks to it. After that the developer plans to put the project on their resume and move on.

Repo: `github.com/ajcodesource/jubi-cli`. Author's handle in the CLI banner: "Hackerdroid".

---

## 2. The developer and how to help them (read this first)

- **Who:** a new-grad software engineer looking for a first job. Their strongest skills today are Python backend work: FastAPI, click CLIs, Postgres and calling LLM APIs. Long term they want to work in **backend, systems and AI/ML infrastructure** (for example, inference engineering).
- **Why Jubi matters:** it's their main portfolio project. They have to be able to **explain and defend its design in interviews**, so they need to understand every part of it, not just have it.
- **Learning mode (important):** the developer is building Jubi to *learn*. They have said they feel AI-written code doesn't stick.
  - Default to **hints, guiding questions, pointers to docs, and reviews of code they wrote**. Don't write implementation code for the parts they're learning (data layer, transactions / Unit of Work, API design, auth) unless they explicitly say something like "just write it".
  - For **design questions** ("could I have X?", "does it make sense to…?"), give a recommendation and the reasoning first. Write code only once they ask for it.
  - When **reviewing their code** ("did I do X right?"), name the problem and where it is (`file:line`), explain why it's wrong, and let them write the fix. Don't silently fix it, even if the request says "and if so, update the rest".
  - Boilerplate outside the learning goals (CLI output formatting, webhook payloads, test fixtures) is fine to write directly.
- **Working style they've set:** `TODO.md` is the single to-do list. Work through it from top to bottom, and only refactor code that the current task touches. Prefer depth and finishing over breadth.

---

## 3. Tech stack

| Area | Choice | Notes |
|---|---|---|
| Language | **Python 3.14** (`requires-python >=3.14`) | Uses `StrEnum` and `X \| None` unions |
| Packaging | **uv** (`uv_build` backend, `uv.lock`) | `src/` layout; console script `jubi = "jubi.main:cli"` |
| API | **FastAPI** (`fastapi[standard]`) | Sync `def` routes; `APIRouter` per domain; DI through `Depends` |
| Models / validation | **Pydantic v2** | `Job`, `JobStatus`, `ResumeAnalysisRequest`, `ResumeModelResponse`, `User` |
| CLI | **click** (+ `pyfiglet` banner) | `rich-click` is installed but not used yet (`main.py` imports plain `click`) |
| HTTP client | **requests** | CLI → API and server → Discord |
| Database | **PostgreSQL** through **psycopg 3** (`psycopg[binary,pool]`) | Raw SQL, no ORM; `psycopg_pool` is installed but **not used yet** |
| LLM | **Google Gemini** (`google-genai`) | `client.interactions.create(model="gemini-3.8-flash", ...)` with JSON-schema structured output |
| PDF | `pypdf` (reads resume text); `fpdf2` (makes fake PDFs in tests) | `fpdf2` sits in main dependencies but is only used by tests |
| File storage | `platformdirs` → `user_data_path("Jubi")/resumes` | On the server's local disk |
| Config | `python-dotenv`, with `.env` at the repo root | Loaded in three different ways (see Tech debt) |
| Notifications | Discord webhook | Splits long messages into 2000-character chunks |
| Tests / lint | `pytest`, `ruff` | Tests run against a **real Postgres test database** |
| Planned deployment | Azure VM (per the architecture diagram) | Not started |

**Environment variables (`.env`, gitignored):** `DATABASE` (Postgres connection string), `TESTDATABASE` (its database name must contain "test"), `WEBHOOK` (Discord webhook URL), `GEMINI_API` (Gemini API key).

---

## 4. Repository layout

```
Jubi/
├── README.md               # Minimal; embeds the architecture diagram
├── TODO.md                 # THE roadmap; work top to bottom
├── img/Jubi.png            # Architecture diagram
├── pyproject.toml          # deps, `jubi` script, [tool.fastapi] entrypoint, pytest pythonpath=src
├── src/jubi/
│   ├── main.py             # click root group `cli` (+ empty `auth` group); registers commands
│   ├── client/             # ── CLIENT SIDE (runs on the laptop) ──
│   │   ├── cmd.py          # click commands: add, list, history, delete, update, analyze, upload, resumes
│   │   ├── controller.py   # thin HTTP layer: one function per endpoint (base URL hardcoded to 127.0.0.1:8000)
│   │   └── auth_cmd.py     # `login` stub (not registered; currently raises TypeError on import)
│   ├── api/                # ── SERVER SIDE ──
│   │   ├── api.py          # FastAPI app; lifespan creates tables; mounts jobs + resume routers
│   │   ├── routes/
│   │   │   ├── jobs_route.py    # /jobs CRUD + /jobs/history
│   │   │   ├── resume_route.py  # /resume upload, list, analyze
│   │   │   └── auth_route.py    # /auth/new (NOT mounted yet)
│   │   └── core/
│   │       ├── models/     # Job.py, ResumeAnalysis.py, User.py (Pydantic)
│   │       ├── services/   # job_service.py, resume_service.py, auth_service.py, notification_service.py
│   │       └── repository/ # database.py, job_repository.py, auth_repository.py, resume_repository.py
│   ├── integrations/
│   │   ├── notifications.py      # Discord webhook client
│   │   └── gemini/
│   │       ├── llm_client.py     # Gemini wrapper → ResumeModelResponse
│   │       └── prompt.md         # system prompt template with {resume} and {description}
│   └── exceptions/exceptions.py  # domain exceptions (Job*Error, Resume*Error, auth errors)
└── tests/                  # conftest.py, test_auth, test_model, test_repositories, test_services,
                            # test_api (empty), test_commands (imports only)
```

---

## 5. Architecture

### 5.1 Request flow

```
User ─► jubi CLI (click, client/cmd.py)
          │  validates input, formats output, turns HTTP errors into click.ClickException
          ▼
        client/controller.py  ── requests ──►  FastAPI (api/api.py)
                                                  │
                         ┌────────────────────────┼─────────────────────────┐
                         ▼                        ▼                         ▼
                  routes/jobs_route        routes/resume_route       routes/auth_route (unmounted)
                         │                        │                         │
                  JobService               ResumeService              AuthServiceAdmin
                  + notification_service   + LLM_Client (Gemini)              │
                    (Discord)              + Notifications (Discord)          │
                         │                        │                         │
                  JobRepository            ResumeRepository            AuthRepository
                         │                        │                         │
                     PostgreSQL           local disk (platformdirs)     PostgreSQL
```

The architecture diagram (`img/Jubi.png`) shows the same picture: User ↔ CLI ↔ FastAPI (on a VM, labelled "Deployment") → Jobs/Resume routes → Job/Resume services → Job repository (PostgreSQL) and Resume repository (hard disk). The Job service sends to the Discord webhook, which reaches the user, and the Resume service calls Gemini.

### 5.2 Layering rules (intended design)

1. **CLI = HTTP client only.** This decision is recorded in `TODO.md`: the CLI never calls services or writes files itself. *Current violation:* `client/controller.py` imports `ResumeService` to read the job-description file, and the CLI and API both import the Pydantic `Job` model from `api/core/models`.
2. **Routes** handle HTTP only. They build services through dependencies, call one service method, and map domain exceptions to status codes and JSON bodies.
3. **Services** hold the business rules (status validation, orchestration). They catch infrastructure errors (`psycopg.Error`, `OSError`) and re-raise them as **domain exceptions** from `jubi/exceptions/exceptions.py`.
4. **Repositories** own all persistence: SQL for Postgres, filesystem operations for resumes. They return raw rows or paths.
5. **Integrations** wrap third-party services (Gemini, Discord).

### 5.3 Dependency injection and transactions

- The services are classes that **receive their dependencies through the constructor**: `JobService(repository)`, `ResumeService(resume_repository, llm_client)` and `AuthServiceAdmin(repo)`. This was a deliberate refactor in Nov 2026 so tests can pass in fakes.
- The jobs and auth routes use FastAPI generator dependencies:
  ```python
  def get_job_service():
      with DatabaseController.get_database() as connection:  # new connection per request
          yield JobService(JobRepository(connection))
  ```
  The resume routes build `ResumeRepository()` / `LLM_Client()` / `ResumeService` inline in each handler instead of using `Depends`.
- Connections are opened with `autocommit=True`. Each repository method wraps its work in `with conn.transaction(), conn.cursor() as cur:`, so **each repository method is its own atomic transaction**. For example, `add_job` inserts into `jobs` and `status_history` together, and `update_job_status` writes history and then updates the job. There is **no Unit of Work spanning several repository calls** yet. The developer fixed a related bug (transactions closing too early after the DI refactor) and is still learning this area.

### 5.4 Error-handling pattern

`psycopg.Error` / `OSError` (repository) → `JobWriteError`, `JobRetrievalError`, `ResumeUploadError`, … (service) → `JSONResponse(status_code=..., content={"success": False, "message": ...})` or `HTTPException(detail=...)` (route) → the CLI's `_error_message(res)` reads `message` or `detail` → `click.ClickException("[ERROR] ...")`.

A failed notification doesn't fail the request. The response carries `notification_sent: false`, and the CLI prints a warning.

---

## 6. Features

### 6.1 CLI commands (`jubi ...`)

| Command | What it does | Endpoint |
|---|---|---|
| `add [NAME] [COMPANY] -d YYYY-MM-DD -s STATUS` | Adds a job. Prompts for anything missing. Validates the status on the client. Warns if Discord failed | `POST /jobs/` |
| `list [-s STATUS ...]` | Lists jobs. The status filter runs **on the client** (`oa` → "online assessment") | `GET /jobs/` |
| `history JOB_ID` | Shows the status timeline (`[date] prev => new`; the first entry prints as "Applied") | `GET /jobs/history?job_id=` |
| `update JOB_ID -s STATUS` | Changes a job's status and logs it in history | `PATCH /jobs/?job_id=&new_status=` |
| `delete JOB_ID` | Asks for confirmation, then deletes the job and its history | `DELETE /jobs/?job_id=` |
| `upload RESUME.pdf` | Stores a resume. Sends the **path**, and the server copies the file from its own disk | `POST /resume/upload?resume_path=` |
| `resumes` | Lists stored resume filenames | `GET /resume/` |
| `analyze JOB_DESCRIPTION.txt` | Reads a local text file and sends its text for analysis. Prints the analysis only if Discord delivery failed (otherwise it goes to Discord) | `POST /resume/analyze` |
| `auth` | Empty group. The `login` command in `auth_cmd.py` is a stub and isn't registered | — |

**Job statuses** (`JobStatus` StrEnum): `applied` (default), `rejected`, `interview`, `ghosted`, `withdrawn`, `online assessment`, `offer`. `Job.convert(str)` maps a string to the enum, or returns `None` if the string isn't a valid status.

### 6.2 API endpoints (mounted)

- `GET /` returns a welcome message. `GET /health` returns `{"status": "ok"}`.
- `GET /jobs/` returns `[[job_id, Job], ...]` (a list of tuples, with no response model).
- `GET /jobs/history?job_id=` returns `{job_name, company, history: [{date_change, prev, new}]}`, or 404. (`TODO.md` planned `/jobs/{job_id}/history`, but the code uses a query parameter.)
- `POST /jobs/` takes a `Job` body and returns 201 with `{posted_job, notification_sent, success, message}`, or 400 / 500.
- `PATCH /jobs/?job_id=&new_status=` returns 200, 400 (invalid status) or 404.
- `DELETE /jobs/?job_id=` returns 200 or 404.
- `POST /resume/upload?resume_path=` copies a PDF from a path on the server into the resume store.
- `GET /resume/` returns `{success, resumes: [filename]}`, or 404 when there are none.
- `POST /resume/analyze` takes `ResumeAnalysisRequest{job_description, resume_id}` and returns `{notification_sent, response: ResumeModelResponse}`. It returns 404 when no resume exists and 500 on Gemini errors. **`resume_id` is ignored**: the server always uses the first resume it finds.

### 6.3 Resume analysis pipeline

1. `ResumeRepository.get_resumes()` lists the PDFs in the resume folder, and the service takes the first one.
2. `pypdf.PdfReader` pulls the text out of the PDF.
3. `LLM_Client.send_prompt()` fills `prompt.md` (a blunt "career counselor" persona aimed at tech roles, which also suggests projects) with the resume and job description. It calls Gemini with `response_format` set to the JSON schema of `ResumeModelResponse` (`match_percent: str`, `apply: bool`, `analysis: str`) and validates the reply with Pydantic.
4. `Notifications.analysis_notif()` posts a summary to Discord, then the full analysis in 2000-character chunks.

### 6.4 Authentication (in progress, not wired up)

- **Design:** separate `users` and `api_keys` tables, so a user can have several keys and keys can be **rotated and revoked** (`revoked_on`).
- **API keys:** `jubi_api_` + `secrets.token_urlsafe(32)`. Only the **SHA-256 hash** is stored, and the plaintext key is returned once.
- **Passwords:** currently hashed with **unsalted SHA-256**.
- `AuthServiceAdmin` supports `add_user`, `authorize_user` (password, with an optional API key), `revoke_API_key`, `generate_new_user_key` and `auth_user_by_API_key`.
- **Not done:** no route is protected (there is no API-key dependency), `auth_route` isn't mounted, the CLI `login` isn't implemented, and jobs and resumes have **no owner** (`jobs` has no `user_id`).
- `tests/test_auth.py` covers adding a user, revoking a key, and authenticating with good and bad credentials.

---

## 7. Data model (PostgreSQL)

Tables are created with `CREATE TABLE IF NOT EXISTS` in `DatabaseController.init_database`, which runs in the FastAPI `lifespan` at startup. There are no migrations.

```sql
jobs           (job_id SERIAL PK, name TEXT, company TEXT, date_applied DATE, status TEXT)
status_history (transaction_id SERIAL PK, job_id INT → jobs, prev_status TEXT, new_status TEXT, date_change DATE)
users          (user_id SERIAL PK, username TEXT NOT NULL, password TEXT UNIQUE NOT NULL)
api_keys       (key_id SERIAL PK, user_id INT → users, api_key TEXT UNIQUE, created_on TIMESTAMPTZ DEFAULT NOW(), revoked_on TIMESTAMPTZ)
```

- Adding a job also writes a `status_history` row with `prev_status = ''`.
- Deleting a job removes its history rows first, because there is no `ON DELETE CASCADE`.
- Status is stored as free `TEXT`, with no `CHECK` constraint. Validation happens only in Python.
- Resumes aren't stored in Postgres. They're files under `platformdirs.user_data_path("Jubi")/resumes` on the server.

---

## 8. Testing

- Run with `uv run pytest` (`pythonpath = ["src"]`). **38 tests pass** as of this snapshot.
- The tests run against a **real Postgres database** from `TESTDATABASE`. An autouse fixture checks that the database name contains "test", **drops all tables** and recreates them before every test. Nearly the same fixture is copied in `conftest.py`, `test_auth.py` and `test_repositories.py`.
- Fakes and mocks: fake LLM clients that raise `google.genai.errors` (in `conftest.py`), `MagicMock` repositories in the service tests, `tmp_path` folders with PDFs generated by `fpdf2` for the resume tests, and `monkeypatch` for webhook failures.
- **Gaps:** `test_api.py` is empty (no `TestClient` tests); `test_commands.py` has only imports and `# TODO CLI RUNNER`; the status-history feature has no tests at any layer (the next item in `TODO.md`).
- **Lint:** `ruff check src` reports about 71 findings, 62 of them auto-fixable. Most are unused imports and variables and unsorted imports. There are also `N999` findings for the PascalCase module names `Job.py`, `User.py` and `ResumeAnalysis.py`.

### Running locally

```bash
uv sync
# .env at repo root: DATABASE, TESTDATABASE, WEBHOOK, GEMINI_API
# Start the API. pyproject sets [tool.fastapi] entrypoint; the app object is jubi.api.api:app.
# The CLI expects the API at http://127.0.0.1:8000.
uv run jubi --help
uv run pytest
```

---

## 9. Roadmap (from `TODO.md`, in order)

0. **Now:** status history. Repository, service, API and CLI are done; **tests for each layer** remain.
1. **Send resume upload through the API.** `POST /resume` should take the PDF itself (multipart) instead of a server-side path, and the CLI should send it through `controller.py`. Partly done already: `analyze` returns 404 when there's no resume, and the CLI checks `notification_sent`.
2. **README:** an overview, how to run it, and the architecture (the diagram exists).
3. **API tests** (`tests/test_api.py`).
4. **API authentication:** finish the users/api_keys split, then protect the routes.
5. **Background worker** for the Gemini and Discord calls, using a Postgres `tasks` table as a queue.
6. **Deploy to Azure:** load `.env` in one place, create tables once at startup, and decide where resumes live (disk, Postgres or blob storage).

Small fixes to make "while already in the file":
- Remove the leftover `# TODO` in `resume_repository.py`.
- The 400 response from `POST /jobs/` says "unexpected server error".
- Status is validated twice (in `controller.postJob` and in `JobService.add_job`).
- The schema is written twice (in `init_database` and `admin_create_tables`).

---

## 10. Known issues and tech debt (found in a code read on 2026-11-28)

*Name these and point to them. In learning mode, let the developer write the fixes.*

**Auth (in progress, so expected to be rough):**
- `auth_route.py` calls `service._admin_generate_API_key`, which doesn't exist (the method is `add_user`). The router also isn't included in `api.py`, and its `tags` says "jobs".
- `AuthRepository._get_user_id`: the SQL has a stray `;` after `FROM users`, which splits off the `WHERE` clause.
- `add_new_api_key` passes the **plaintext** password to `_get_user_id`, but the table stores hashes. Its `cursor.fetchone()` also runs after the `with` block has closed the cursor.
- `generate_new_user_key` unpacks `_, new_api_key = self._generate_api_key()`, so it keeps the *hash* and throws away the key. It then calls `authorize_user` with that new key, which can't match the stored one.
- Schema: `password` is `UNIQUE` but `username` isn't (it looks backwards).
- Passwords use fast, unsalted SHA-256. That's fine for API keys (high-entropy random values) but not for passwords, which need a slow, salted KDF (argon2/bcrypt).
- `auth_user_by_API_key` returns the password hash to its caller.
- `client/auth_cmd.py` raises `TypeError` on import because plain `click.argument` doesn't accept `help=` (rich-click's does).

**Data layer:**
- A new connection is opened for every request. `psycopg_pool.ConnectionPool` is installed but unused.
- `status_history.date_change` is a `DATE`, so several changes on the same day can't be ordered (`ORDER BY date_change`).
- No migrations, no `CHECK` constraint on status, no `ON DELETE CASCADE`, and no `user_id` on `jobs`.
- `GET /jobs/` returns raw tuples, not a response model with an `id` field.

**API / CLI:**
- Response shapes are inconsistent (`HTTPException.detail` in some places, `JSONResponse.message` in others), and every route repeats `try/except` blocks. FastAPI's `app.exception_handler` would centralize this.
- `/resume/analyze` doesn't catch every failure: a missing `WEBHOOK` raises `RuntimeError` in `Notifications()`, and a Gemini reply with no text raises `ValueError`. Both become unhandled 500s.
- Uploading by server-side path only works when the CLI and API share a filesystem, so it **will break once the API is on Azure**.
- The base URL `http://127.0.0.1:8000` is hardcoded in every `controller.py` function.
- `.env` is loaded three ways: `database.py` (`parents[5]`), `notifications.py` (`parents[3]`) and `llm_client.py` (a bare `load_dotenv()`, which depends on the current directory).
- The Discord and Gemini calls run synchronously inside the request (the background worker is planned).
- `/health` declares `status_code` as a function parameter, so it shows up as a query parameter.
- The Discord message text hardcodes a personal greeting, and `fpdf2` should be a dev dependency.

---

## 11. Project history (32 commits, Aug–Nov 2026)

- **Aug–Sep 2026:** started as a local CLI, probably on an embedded file DB (`*.db` is still in `.gitignore`). Added a FastAPI layer and the first tests.
- **Late Oct:** migrated to PostgreSQL and added resume analysis with the Gemini integration.
- **Early Nov:** Discord notifications. Exceptions moved into their own module and integrations into `integrations/`. The analyze endpoint became `POST` with the job description in the body.
- **Mid Nov:** dependency-injection refactor (class-based services and repositories), tests updated for DI, a fake filesystem for the resume tests, the status-history feature, and the resume upload/list commands.
- **Late Nov:** moved `core/` under `api/` to separate server code from client code, added the architecture diagram, and started API-key authentication.

---

## 12. Growth path: what to learn through Jubi

These map the remaining work to skills employers look for in **backend, systems and ML-infrastructure** roles. Present them as directions and questions, not finished code.

1. **Testing discipline.** API tests with FastAPI's `TestClient` and `app.dependency_overrides` (swapping in fake services and repositories); CLI tests with click's `CliRunner`; when to use fakes versus mocks; sharing fixtures through `conftest.py` instead of copying them. Then CI with GitHub Actions running `ruff` and `pytest` against a Postgres service container.
2. **Data layer depth.** Unit of Work (one transaction across several repository calls); connection pooling; schema migrations (Alembic, or numbered SQL files); constraints that enforce rules in the database (`CHECK`, `UNIQUE`, `ON DELETE CASCADE`, `TIMESTAMPTZ`); indexes; `EXPLAIN`.
3. **Security fundamentals.** Password KDFs (argon2) compared with plain hashes; API-key auth as a FastAPI dependency (`APIKeyHeader`/`Security`); per-user data ownership; secrets management in the cloud; why routes should return the same error for "no such user" and "wrong password".
4. **API design.** Resource-oriented paths (`/jobs/{id}/history`), `response_model`, a consistent error envelope through exception handlers, the right status codes, multipart file upload (`UploadFile`), versioning.
5. **Async work and queues (systems-flavoured).** A Postgres-backed job queue with `SELECT … FOR UPDATE SKIP LOCKED`, retries with backoff, idempotency, and a worker process that runs separately from the API. This is a strong interview story and leads into infrastructure work.
6. **Deployment and operations.** Typed config (`pydantic-settings`), Docker, Azure (VM or App Service plus Azure Database for PostgreSQL, Blob Storage for resumes), structured logging, health checks, environment-specific config for the CLI's base URL.
7. **LLM integration engineering.** Structured outputs, prompt versioning, timeouts and retries, cost and latency awareness, and testing LLM code with fakes. This connects to the developer's long-term AI-infrastructure goal.
8. **Code quality.** `ruff --fix`, `snake_case` module names, type hints checked with pyright or mypy, removing duplicated validation and schema.
9. **Interview readiness.** For each layer, be able to explain *why* it's built this way: the CLI as a thin client, DI for testability, a transaction per repository method, hashed API keys with revocation, and the trade-offs that remain.

After Jubi ships, the developer's longer-term plan (at lower intensity, behind the job search) is a Redis clone in C, then Karpathy's *Zero to Hero*, then an inference server based on `llama2.c`.
