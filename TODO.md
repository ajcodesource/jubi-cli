# Jubi TODO

**Finish line:** the API and the background worker run on Azure, and the CLI on my laptop talks to them over HTTPS.

This is the only to-do list. Work from top to bottom, and only refactor code that the current task touches. Each phase ends with a **Done when** check. Don't start the next phase until it passes.

Each phase also has:
- **Read first:** docs and articles to read before you write code.
- **Be able to answer:** questions an interviewer could ask about that phase. Write your answers in `DESIGN.md` as you go. Phase 8 turns that file into the write-up.

| # | Phase | Why it's in this spot |
|---|---|---|
| 1 | Finish status history | Close the open item |
| 2 | Foundations | Every later phase needs the config, connection pool and migrations |
| 3 | Resume upload through the API | Uploading by path breaks once the API isn't on your laptop |
| 4 | API and CLI tests, then CI | Gives you a safety net before auth changes every route |
| 5 | Authentication | Needed before anything goes on the public internet |
| 6 | Background worker | The last system |
| 7 | Deploy to Azure | The finish line |
| 8 | README and interview prep | Ship it |

---

## Phase 1: Finish status history

- [x] Repository, service, API (`GET /jobs/history`) and CLI (`jubi history`)
- [x] Fix transactions closing too early after the DI refactor
- [ ] Repository tests in `tests/test_repositories.py`
    - [x] Rows come back oldest first
    - [x] An unknown `job_id` returns `[]`
    - [x] `add_job` writes the first history row with `prev_status = ''`
    - [x] `update_job_status` adds a row with the right previous and new status
- [x] Service tests in `tests/test_services.py`, using a `MagicMock` repository
    - [x] It returns what the repository returns
    - [x] A `psycopg.Error` from the repository becomes a `JobRetrievalError`
- API and CLI tests for history come in Phase 4, where you set up `TestClient` and `CliRunner`.

**Read first**
- [pytest: How to use fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html)
- [unittest.mock: Getting started](https://docs.python.org/3/library/unittest.mock-examples.html)

**Done when:** `uv run pytest` passes with the new tests.

---

## Phase 2: Foundations

The worker, the tests and the deployed server all need config, database connections and the schema to work the same way. Fix them once, here.

- [ ] **Config in one place**
    - [x] One `Settings` class (pydantic-settings) that holds the database URL, test database URL, Gemini key and Discord webhook. You choose the names.
    - [x] Delete the three `load_dotenv` calls in `database.py`, `notifications.py` and `llm_client.py`. Everything reads from `Settings` instead.
    - [x] A missing variable fails when the server starts, not in the middle of a request. Today a missing `WEBHOOK` is an unhandled 500 in `/resume/analyze`.
- [ ] **Connection pool**
    - [ ] Open a `psycopg_pool.ConnectionPool` in the FastAPI `lifespan` and close it on shutdown.
    - [ ] `get_job_service`, and later the other dependencies, borrow a connection from the pool instead of opening a new one.
    - [ ] Keep `autocommit=True` and the `with conn.transaction()` in each repository method, so behaviour doesn't change.
- [ ] **Schema in one place, with migrations**
    - [ ] Move the `CREATE TABLE` SQL into numbered files: `migrations/001_initial.sql`, and so on.
    - [ ] Write a small runner that applies the files not yet recorded in a `schema_migrations` table, each file in its own transaction.
    - [ ] Run it when the API starts, and also from a command you can run by hand on the server.
    - [ ] Delete `init_database` and `admin_create_tables` (today the schema is written out twice).
    - [ ] Tests build the test database with the same runner.
- [ ] **One test database fixture:** keep it in `tests/conftest.py` and delete the copies in `test_auth.py` and `test_repositories.py`.

**Read first**
- [pydantic-settings](https://pydantic.dev/docs/validation/latest/concepts/pydantic_settings/) and [FastAPI: Settings and environment variables](https://fastapi.tiangolo.com/advanced/settings/)
- [The Twelve-Factor App: III. Config](https://12factor.net/config) and [IV. Backing services](https://12factor.net/backing-services)
- [psycopg: Connection pools](https://www.psycopg.org/psycopg3/docs/advanced/pool.html)
- [FastAPI: Lifespan events](https://fastapi.tiangolo.com/advanced/events/)
- [PostgreSQL wiki: Transactional DDL](https://wiki.postgresql.org/wiki/Transactional_DDL_in_PostgreSQL:_A_Competitive_Analysis)
- [Alembic tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html). Skim it to compare your runner with what most teams use.

**Be able to answer**
- Why does opening a new connection for every request get worse once Postgres is on another machine?
- Once the app is deployed, why can't you change the schema by dropping and recreating tables?
- What happens if a migration fails halfway through? Why does Postgres make that easier to handle than MySQL does?

**Done when:** `load_dotenv` appears nowhere in `src/` (pydantic-settings reads `.env` itself), a fresh empty database gets its whole schema from the migration files, and `uv run pytest` passes.

---

## Phase 3: Send resume upload through the API

Today `jubi upload` sends a file *path*, and the server copies the file from its own disk. That only works while the CLI and the API are on the same machine.

- [x] `analyze` returns 404 when no resume has been uploaded
- [x] CLI `analyze` checks `notification_sent` before it prints success
- [ ] **Decide where resumes live.** Recommendation: a `resumes` table in Postgres with a `BYTEA` column.
    - Why: the API and the worker (Phase 6) will run in separate containers that don't share a disk. A resume is under 1 MB. Postgres is already backed up. You also get real `resume_id`s; today `resume_id` is ignored and the first file on disk wins.
    - The alternative is Azure Blob Storage. It's the usual choice for large files, but it adds a service, an SDK and another set of credentials.
    - Write the choice and your reasons in `DESIGN.md`.
- [ ] A migration for the `resumes` table. Decide whether to store the extracted text at upload time, at analysis time, or both.
- [ ] Rewrite `ResumeRepository` on top of Postgres, with the connection passed in (the same style as `JobRepository`). Update its tests.
- [ ] The resume routes get their service through `Depends`, like the jobs routes do. Stop building it inside each handler.
- [ ] `POST /resume` takes an `UploadFile`
    - [ ] Reject anything that isn't a PDF: check that the file starts with `%PDF-`, and don't trust the filename or the content type
    - [ ] Reject files over a size limit you choose (2 MB, say) with a 413
- [ ] `GET /resume` returns `id`, `filename` and `uploaded_at` for each resume
- [ ] `POST /resume/analyze` uses `resume_id`, and returns 404 if that resume doesn't exist
- [ ] CLI `upload` sends the file's bytes as multipart form data through `controller.py`
- [ ] CLI `analyze` reads the job description file itself, and `controller.py` stops importing `ResumeService` (the CLI must not import server code)
- [ ] CLI `resumes` shows ids, and `analyze` takes `--resume-id` (the default is the newest resume)
- [ ] Delete the `platformdirs` storage code and the leftover `# TODO` in `resume_repository.py`

**Read first**
- [FastAPI: Request files](https://fastapi.tiangolo.com/tutorial/request-files/)
- [requests: POST a multipart-encoded file](https://requests.readthedocs.io/en/latest/user/quickstart/#post-a-multipart-encoded-file)
- [PostgreSQL: Binary data types](https://www.postgresql.org/docs/current/datatype-binary.html)
- [OWASP: File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)

**Be able to answer**
- Why can't the server open a path that lives on your laptop?
- Why check the file's first bytes instead of its `.pdf` extension?
- What happens if someone uploads a 500 MB file? Where should the size limit be enforced?

**Done when:** `jubi upload ~/Downloads/resume.pdf` works, `jubi resumes` lists it with an id, and nothing on the server reads a path sent by the client.

---

## Phase 4: API and CLI tests, then CI

Auth (Phase 5) changes every route. Put tests around the routes first so you can tell what you broke.

- [ ] **Pick one error shape before you write the tests**, because the tests will lock it in
    - [ ] Today some routes raise `HTTPException(detail=...)` and others return `JSONResponse({"success": ..., "message": ...})`. Choose one.
    - [ ] Register `app.exception_handler`s that map domain exceptions to status codes (`JobRetrievalError` to 500, `JobValidationError` to 400, and so on), so the routes can drop their `try/except` blocks.
    - [ ] This also fixes the 400 from `POST /jobs/` that says "unexpected server error".
- [ ] `GET /jobs/` returns a list of objects with a `job_id` field (use a `response_model`) instead of `[id, Job]` pairs. Update `jubi list` to match.
- [ ] Move history to `GET /jobs/{job_id}/history`. The controller also calls `/jobs/history/` with a trailing slash, which costs an extra 307 redirect.
- [ ] `tests/test_api.py`, using `TestClient` and `app.dependency_overrides` to swap in fake services (no database)
    - [ ] Every route: the success case and each error status it can return
    - [ ] History: 200 with rows, and 404 for an unknown job
- [ ] `tests/test_commands.py`, using click's `CliRunner`, with the `controller` functions monkeypatched to return fake responses
    - [ ] Each command: the success output, the 404 output and the "server unreachable" output
    - [ ] The output format of `jubi history`
- [ ] Run `uv run ruff check --fix src tests`, and rename `Job.py`, `User.py` and `ResumeAnalysis.py` to snake_case
- [ ] Move `fpdf2` to the `dev` dependency group (only the tests use it)
- [ ] **CI:** a GitHub Actions workflow that runs `ruff` and `pytest` against a Postgres service container on every push

**Read first**
- [FastAPI: Testing](https://fastapi.tiangolo.com/tutorial/testing/) and [Testing dependencies with overrides](https://fastapi.tiangolo.com/advanced/testing-dependencies/)
- [FastAPI: Handling errors](https://fastapi.tiangolo.com/tutorial/handling-errors/), especially the section on custom exception handlers
- [FastAPI: Response model](https://fastapi.tiangolo.com/tutorial/response-model/)
- [Click: Testing click applications](https://click.palletsprojects.com/en/stable/testing/)
- [GitHub Actions: Creating PostgreSQL service containers](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers)
- [uv: Using uv in GitHub Actions](https://docs.astral.sh/uv/guides/integration/github/)
- [Martin Fowler: Mocks Aren't Stubs](https://martinfowler.com/articles/mocksArentStubs.html)

**Be able to answer**
- What's the difference between a fake and a `MagicMock`, and where did you use each one?
- What does `dependency_overrides` let you skip, and what does that mean your API tests *don't* prove?
- Why run a real Postgres in CI instead of mocking the repository everywhere?

**Done when:** CI is green on GitHub, and every route and every command has at least one test.

---

## Phase 5: Authentication

Once the API is on the internet, anyone who finds the URL can read your jobs and spend your Gemini quota. Finish auth before you deploy.

**First, fix the bugs found in the last code read.** For each one, work out why it's wrong before you fix it.
- [ ] `auth_route.py`: it calls `service._admin_generate_API_key`, which doesn't exist; its `tags` says `"jobs"`; and `api.py` never includes the router
- [ ] `auth_repository.py:13`: look closely at the `FROM users` line in `_get_user_id`
- [ ] `auth_repository.py:30`: which password does `add_new_api_key` look the user up with, and what does the table store?
- [ ] `auth_repository.py:43`: is the cursor still open when `fetchone()` runs?
- [ ] `auth_service.py:40`: which half of the tuple from `_generate_api_key()` does `generate_new_user_key` keep? Then, why does it call `authorize_user` with the *new* key?
- [ ] `auth_service.py:66`: `get_hashed_api_key` returns one row. What happens once a user has two active keys?
- [ ] `auth_service.py:92`: `auth_user_by_API_key` hands the password hash back to its caller
- [ ] Schema: `password` is `UNIQUE` and `username` isn't. Fix it with a migration.
- [ ] `client/auth_cmd.py:20`: raises `TypeError` on import, because plain `click.argument` has no `help=` parameter

**Then build it.**
- [ ] Hash passwords with argon2 (`argon2-cffi`) instead of SHA-256. Keep SHA-256 for API keys.
- [ ] Decide how accounts get created. Recommendation: no public sign-up route. A command you run on the server (for example `python -m jubi.admin create-user`) creates the user and prints the first key once. A public sign-up route would let strangers spend your Gemini quota.
- [ ] A `get_current_user` dependency that reads the key from an `X-API-Key` header (`APIKeyHeader`) and returns the user, or 401
    - [ ] The same 401 for a missing, unknown or revoked key
    - [ ] Apply it to the jobs and resume routers (`dependencies=` on the router), and leave `/` and `/health` open
- [ ] **Ownership:** a migration that adds `user_id` to `jobs` and `resumes`, and every repository query filters by `user_id`
- [ ] Routes to rotate a key (the new key needs the password) and to revoke a key
- [ ] CLI
    - [ ] `jubi login` asks for a username and password, then saves the key in a config file under `platformdirs.user_config_path("jubi")` with `0600` permissions
    - [ ] The API URL comes from that config file or from `JUBI_API_URL`. This replaces the hardcoded `http://127.0.0.1:8000` in every `controller.py` function.
    - [ ] `controller.py` sends `X-API-Key` on every request, and a 401 tells you to run `jubi login`
- [ ] Tests
    - [ ] Every protected route returns 401 with no key, a wrong key and a revoked key
    - [ ] With two users, user A gets a 404 for user B's job on GET, PATCH and DELETE

**Read first**
- [OWASP: Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- [OWASP: Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html), especially the section on error messages
- [OWASP API Security: API1 Broken Object Level Authorization](https://api-security.owasp.org/editions/2023/en/0xa1-broken-object-level-authorization/)
- [FastAPI: Security](https://fastapi.tiangolo.com/tutorial/security/) and the [`APIKeyHeader` reference](https://fastapi.tiangolo.com/reference/security/#fastapi.security.APIKeyHeader)
- [argon2-cffi](https://argon2-cffi.readthedocs.io/en/stable/)
- Python's [`secrets`](https://docs.python.org/3/library/secrets.html) module and [`hmac.compare_digest`](https://docs.python.org/3/library/hmac.html#hmac.compare_digest)

**Be able to answer**
- Why is a fast hash like SHA-256 fine for API keys but not for passwords?
- Why store only the hash of an API key? What happens if the database leaks?
- Why return 404, not 403, for another user's job?
- Why give the same error for "no such user" and "wrong password"?

**Done when:** every route except `/` and `/health` needs a valid key, and two users can't see each other's data.

---

## Phase 6: Background worker (the last system)

**Goal:** the Gemini and Discord calls move out of the request. The API writes a row to a `tasks` table and returns right away. A separate worker process picks the task up, runs it, and retries it if it fails.

```text
jubi analyze ──► POST /resume/analyze ──► INSERT task (queued) ──► 202 {task_id}

worker loop:  claim task (FOR UPDATE SKIP LOCKED) ──► run handler ──► Gemini ──► mark succeeded
                                                                           └──► enqueue Discord task

jubi task <id> ──► GET /tasks/{id} ──► status + result
```

### 6a. Design (write it in `DESIGN.md` before you code)
- [ ] Why a Postgres table and not Redis with Celery or RQ? Hint: there's no new service to run or pay for, and a task can be inserted in the *same transaction* as the job it belongs to. At what load would you switch?
- [ ] Why not FastAPI's `BackgroundTasks`? Hint: which process does it run in, and what happens to it when the API restarts?
- [ ] List the work that moves to the queue: resume analysis (Gemini), the job-added notification (Discord) and the analysis-finished notification (Discord)
- [ ] API contract: `POST /resume/analyze` returns `202 Accepted` with a `task_id`, and `GET /tasks/{task_id}` returns the status and the result or error. Only the task's owner can read it.

### 6b. Queue table and repository
- [ ] A migration for the `tasks` table. Choose the columns yourself. You'll need to store: the owner, the kind of task, its payload (`JSONB`), its status (with a `CHECK` on queued, running, succeeded and failed), attempts so far and the maximum, when it may next run, when it was locked, the last error, the result, and created/updated timestamps.
- [ ] An index that makes "find the next task to run" fast. Look up partial indexes.
- [ ] `TaskRepository` with `enqueue`, `claim_next`, `mark_succeeded`, `mark_failed` and `get` (by id and owner)
- [ ] `claim_next` is one short transaction: select the oldest runnable task with `FOR UPDATE SKIP LOCKED`, set it to running, add one to its attempts and set `locked_at`
- [ ] Test: two connections call `claim_next` at the same time and get *different* tasks. Write this test before you write the worker.

### 6c. Worker process
- [ ] Handlers: a dict that maps each task kind to a function. Handlers receive their dependencies (LLM client, notifier, repositories) as arguments, so tests can pass fakes.
- [ ] `run_once()` claims one task, runs its handler and records the outcome. It returns whether it found any work.
- [ ] `python -m jubi.worker` calls `run_once()` in a loop, sleeps for a poll interval (from `Settings`) when the queue is empty, and logs when each task starts, when it ends, and how long it took
- [ ] **Retries:** on failure, set the next run time to now plus exponential backoff with jitter. After the maximum number of attempts, set the status to `failed` and keep the last error.
- [ ] Decide which errors get retried (Gemini 429 and 5xx, timeouts, network errors) and which fail straight away (a PDF with no text, a validation error)
- [ ] Add a timeout to the Gemini call, so a request that hangs can't block the worker forever
- [ ] **Stuck tasks:** if the worker dies mid-task, the row stays `running` forever. Make `claim_next` also pick up `running` tasks whose `locked_at` is older than a timeout you choose.
- [ ] **Graceful shutdown:** on SIGTERM or SIGINT, finish the current task and then exit. `docker stop` sends SIGTERM, then SIGKILL 10 seconds later.

### 6d. Wire it in
- [ ] **Enqueue in the same transaction:** `POST /jobs/` inserts the job, its first history row and the notification task in *one* transaction. This is the Unit of Work you haven't needed until now: the repository methods take a connection that's already inside a transaction.
- [ ] `POST /resume/analyze` enqueues an analysis task and returns 202. When the analysis handler succeeds, it enqueues the Discord task.
- [ ] Remove `notification_sent` from the API responses and the CLI, because delivery is now the worker's job
- [ ] A `GET /tasks/{task_id}` route (owner only; anyone else gets 404)
- [ ] CLI: `jubi analyze` prints the task id and polls `GET /tasks/{id}` until the task finishes, with a timeout and a `--no-wait` flag. `jubi task <id>` shows a task later.
- [ ] **Idempotency:** each task runs *at least* once. If the worker crashes after Discord accepted a message but before `mark_succeeded`, the message goes out twice. Decide whether that's acceptable for each kind of task and write down why.

### 6e. Tests
- [ ] `run_once()` against the test database with fake handlers: success; a retryable failure (rescheduled with a later run time); a permanent failure; the attempt limit reached; a stale `running` task picked up again
- [ ] `POST /jobs/`: if enqueuing the task fails, the job isn't saved either
- [ ] `GET /tasks/{id}`: the owner gets the task, and another user gets 404
- [ ] Stretch: wake the worker with Postgres `LISTEN`/`NOTIFY` instead of polling

**Read first**
- [PostgreSQL: The locking clause (`FOR UPDATE ... SKIP LOCKED`)](https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE)
- [Craig Ringer: What is SKIP LOCKED for in PostgreSQL 9.5?](https://web.archive.org/web/20240121104409/https://www.2ndquadrant.com/en/blog/what-is-select-skip-locked-for-in-postgresql-9-5/)
- [Brandur Leach: Postgres Job Queues & Failure By MVCC](https://brandur.org/postgres-queues), on why long-running transactions hurt a queue table
- [Brandur Leach: Transactionally Staged Job Drains in Postgres](https://brandur.org/job-drain)
- [microservices.io: Transactional outbox](https://microservices.io/patterns/data/transactional-outbox.html)
- [AWS Builders' Library: Timeouts, retries, and backoff with jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter)
- [Stripe: Designing robust and predictable APIs with idempotency](https://stripe.com/blog/idempotency)
- [PostgreSQL: Partial indexes](https://www.postgresql.org/docs/current/indexes-partial.html)
- [Python: the `signal` module](https://docs.python.org/3/library/signal.html)
- [MDN: 202 Accepted](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status/202)
- [FastAPI: Background tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/), to see what you're *not* using and why
- *Designing Data-Intensive Applications* (Martin Kleppmann), chapter 11, the "Message brokers" section
- Once yours works: the docs for [Procrastinate](https://procrastinate.readthedocs.io/), a Python task queue built on Postgres. Compare its design with yours.

**Be able to answer**
- Walk through what happens when two workers poll at the same moment.
- Why does the claim need its own short transaction, separate from the Gemini call?
- What does "at least once" mean here, and where could a duplicate come from?
- Why do retries need jitter?
- What would break if you enqueued the notification *after* committing the job?

**Done when:** with the API and one worker running locally, `jubi analyze job.txt` returns a task id at once and shows the result later; killing the worker mid-task and restarting it still finishes the task; and a handler that keeps raising a retryable error ends as `failed` after the attempt limit, with growing gaps between attempts.

---

## Phase 7: Deploy to Azure

**Recommended setup:** one Linux VM running Docker Compose with three containers (API, worker and Caddy), plus **Azure Database for PostgreSQL flexible server**.
- Why a VM: it matches your architecture diagram, and you learn the parts a managed platform would hide (ports, TLS, restarts, logs).
- Why managed Postgres: Azure handles backups and patching, and the VM becomes disposable because no data lives on it.
- Why Caddy: free, automatic HTTPS. API keys travel in a header, so plain HTTP would leak them.

### 7a. Run it in containers on your laptop first
- [ ] A `Dockerfile` built with uv (multi-stage). One image, two commands: the API (`fastapi run` or `uvicorn`) and the worker (`python -m jubi.worker`).
- [ ] A `.dockerignore` that leaves out `.env`, `.venv`, `.git` and the caches
- [ ] `docker-compose.yml` with `api`, `worker` and a local `postgres` for development, configured through `env_file`
- [ ] `/health` runs `SELECT 1` and returns 503 when the database is down. This also fixes `status_code` showing up as a query parameter. Use it as the Compose `healthcheck`.
- [ ] Replace `print` calls with `logging` to stdout, with timestamps, in the API and the worker
- [ ] Run the full flow against the containers: `login`, `add`, `list`, `history`, `upload`, then `analyze`, and check that the Discord message arrives

### 7b. Azure resources
- [ ] Create an Azure account and check what the [free account](https://azure.microsoft.com/en-us/pricing/free-services) includes right now. It has included 12 months of a small Linux VM and a small flexible server, but confirm the current terms.
- [ ] **Set a budget alert before you create anything** (for example, $10 a month)
- [ ] Put everything in one resource group, so tearing it all down is one command
- [ ] A Postgres flexible server at the smallest Burstable size. Its firewall allows only the VM's IP. Connect with `sslmode=require`, and create a `jubi` database plus an app user that isn't the admin.
- [ ] An Ubuntu LTS VM at the smallest size, with SSH key login only
- [ ] Network security group: port 22 from your IP only; ports 80 and 443 from anywhere
- [ ] Give the VM's public IP a DNS name label (`<name>.<region>.cloudapp.azure.com`) so Caddy can get a certificate for it

### 7c. Ship it
- [ ] Install Docker Engine on the VM
- [ ] A production Compose file with `api`, `worker` and `caddy` (no local Postgres), and `restart: unless-stopped` on each service
- [ ] A `Caddyfile` that sends your DNS name to `reverse_proxy api:8000` and sets a request body size limit for uploads
- [ ] Keep secrets in a `.env` on the VM with `chmod 600`. Never commit it.
- [ ] Run the migrations against the Azure database, create your user with the admin command, and save the key
- [ ] Reboot the VM and check that everything comes back up by itself
- [ ] On your laptop: set `JUBI_API_URL=https://<name>.<region>.cloudapp.azure.com`, run `jubi login`, then run the full flow
- [ ] Write `RUNBOOK.md` (or a README section): how to deploy a new version, run migrations, read logs, restart the worker and roll back
- [ ] Stretch: a GitHub Actions workflow that builds the image, pushes it to GitHub Container Registry and deploys over SSH on every push to `main`

**Read first**
- [FastAPI: Deployment concepts](https://fastapi.tiangolo.com/deployment/concepts/) (start here) and [About HTTPS](https://fastapi.tiangolo.com/deployment/https/)
- [FastAPI in containers (Docker)](https://fastapi.tiangolo.com/deployment/docker/)
- [uv: Using uv in Docker](https://docs.astral.sh/uv/guides/integration/docker/)
- [Docker Compose quickstart](https://docs.docker.com/compose/gettingstarted/)
- [Caddy: Reverse proxy quick-start](https://caddyserver.com/docs/quick-starts/reverse-proxy) and [Automatic HTTPS](https://caddyserver.com/docs/automatic-https)
- [The Twelve-Factor App: VI. Processes](https://12factor.net/processes), [IX. Disposability](https://12factor.net/disposability) and [XI. Logs](https://12factor.net/logs)
- [Azure: Create a Linux VM with the Azure CLI](https://learn.microsoft.com/en-us/azure/virtual-machines/linux/quick-create-cli)
- [Azure: Create a fully qualified domain name for a VM](https://learn.microsoft.com/en-us/azure/virtual-machines/create-fqdn)
- [Azure: Network security groups](https://learn.microsoft.com/en-us/azure/virtual-network/network-security-groups-overview)
- [Azure Database for PostgreSQL flexible server: Quickstart](https://learn.microsoft.com/en-us/azure/postgresql/configure-maintain/quickstart-create-server)
- [Azure: Create and manage budgets](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-acm-create-budgets)
- [Docker Engine: Install on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)

**Be able to answer**
- Trace one HTTPS request from your laptop to Postgres and back. Where does TLS end?
- What happens to a running task when you redeploy the worker?
- Where do the secrets live, and who can read them?
- How would you go to three workers? What, if anything, would you have to change?

**Done when (the finish line):** from your laptop, over HTTPS, you can log in, add and update jobs, upload a resume and get its analysis in Discord, and everything still works after the VM reboots.

---

## Phase 8: README and interview prep

- [ ] README
    - [ ] What Jubi does in two sentences, plus a short terminal recording or GIF
    - [ ] How to install the CLI and run `jubi login`
    - [ ] A command reference
    - [ ] How to run it locally with Docker Compose
    - [ ] The CI status badge
- [ ] Update `img/Jubi.png` to show the worker, the `tasks` table, resumes in Postgres, Caddy and HTTPS, and the Azure VM with managed Postgres
- [ ] Finish `DESIGN.md`: a short section for each decision and its trade-off (thin CLI, DI for testability, one transaction per repository method and where you needed a Unit of Work, a Postgres queue instead of Redis, at-least-once delivery, SHA-256 for keys and argon2 for passwords, resumes in Postgres, a VM with managed Postgres)
- [ ] Practise saying it out loud: `jubi analyze` end to end, from the keypress to the Discord message, in under three minutes
- [ ] Write 2–3 resume bullets, with numbers where you have them (test count, retry behaviour, how long `analyze` takes to return before and after the worker)
- [ ] Decide whether to keep it running (and keep the budget alert) or tear it down (delete the resource group) once interviews are over

**Read first**
- [Make a README](https://www.makeareadme.com/)
- [Architecture decision records](https://adr.github.io/)
- [GitHub: Adding a workflow status badge](https://docs.github.com/en/actions/how-tos/monitor-workflows/add-a-status-badge)
- [asciinema](https://asciinema.org/), for terminal recordings

---

## Small fixes (do these when you're already in the file)

- Job status is validated in both `controller.postJob` and `JobService.add_job`. The server should be the single source of truth.
- `status_history.date_change` is a `DATE`, so changes made on the same day can't be ordered. Make it `TIMESTAMPTZ` in a migration.
- `status_history` has no `ON DELETE CASCADE`, so deleting a job has to delete its history by hand first
- Job status is free `TEXT`, with no `CHECK` constraint in the database
- The Discord message text hardcodes a personal greeting
- `rich-click` is installed, but `main.py` imports plain `click`. Use it or remove it.
- The CLI imports the server's `Job` model from `jubi.api.core.models`

---

# Version 2: Beyond CRUD (start only after Phase 8 ships)

V1 gets Jubi deployed and tested. Version 2 turns it from a tracked CRUD app with an LLM call into a **systems + AI-engineering** project: idempotent APIs, content-addressed LLM caching, vector retrieval, outcome analytics, and offline evals.

Keep the same rule: finish each phase's **Done when** check and write your trade-offs in `DESIGN.md` before moving to the next.

| # | Phase | Why it's in this spot |
|---|---|---|
| V2.1 | Linked analyses, caching & telemetry | Connects AI outputs to tracked jobs and stops paying twice for identical inputs |
| V2.2 | Idempotency, rate limiting & `LISTEN/NOTIFY` | Hardens the API–worker boundary with real distributed-systems primitives |
| V2.3 | Hybrid matching with `pgvector` | Adds retrieve-and-rank before spending LLM tokens |
| V2.4 | State machine, funnel analytics & sweeps | Turns `status_history` + `resume_analyses` into closed-loop insights and automation |
| V2.5 | Offline LLM evaluation harness | Proves prompt/model changes improve accuracy instead of guessing |

---

## Phase V2.1: Linked analyses, content-addressed caching & telemetry

Today `POST /resume/analyze` returns an unstored blob of text, has no link to a job in `jobs`, and re-runs Gemini even on identical inputs.

- [ ] **Schema & migration (`resume_analyses` table)**
    - [ ] Columns: `analysis_id`, `user_id`, `resume_id`, `job_id` (nullable `ON DELETE SET NULL`), `cache_key`, `model`, `prompt_version`, `match_percent`, `apply`, `structured_result` (`JSONB`), `input_tokens`, `output_tokens`, `latency_ms`, `cached`, `created_at`
    - [ ] Add a `UNIQUE (user_id, cache_key)` constraint (or unique index) so repeat analyses hit Postgres instead of Gemini
- [ ] **Structured skill-gap output**
    - [ ] Expand `ResumeModelResponse` beyond a single text field: `match_score: int`, `apply: bool`, `matched_skills: list[str]`, `missing_skills: list[str]`, `bullet_rewrites: list[str]`, `summary: str`
    - [ ] Replace `str.format()` in `llm_client.py` with safe literal token replacement so `{` and `}` inside resumes or JDs never raise `KeyError`
- [ ] **Content-addressed cache & telemetry**
    - [ ] Compute `cache_key = sha256(resume_sha256 + normalized_jd + prompt_version + model)`
    - [ ] On analysis: look up `cache_key` first; on cache hit, return the saved result immediately (`0` tokens, `cached=True`) unless `--refresh` is passed
    - [ ] On cache miss: record Gemini `input_tokens`, `output_tokens`, and wall-clock `latency_ms` in `resume_analyses`
- [ ] **Wire it through API & CLI**
    - [ ] Allow `jubi analyze <jd.txt> --job-id <id>` (and `--refresh` to bypass cache)
    - [ ] Add `GET /analytics/llm-usage` (or `jubi usage`) showing cache hit rate, total tokens, and p50/p95 latency
- [ ] **Tests**
    - [ ] Same `(resume, jd, prompt_version)` analyzed twice calls the fake `LLM_Client` **once**
    - [ ] Changing `prompt_version` or passing `--refresh` misses the cache and writes a new run

**Read first**
- [Google Gemini API: Structured outputs](https://ai.google.dev/gemini-api/docs/structured-output)
- [Google Gemini API: Token counting & usage metadata](https://ai.google.dev/gemini-api/docs/tokens)

**Be able to answer**
- Why include `prompt_version` and `model` inside the cache key instead of hashing only the resume and job description?
- What breaks if two concurrent requests miss the cache for the same `cache_key` at the exact same moment, and how does `INSERT ... ON CONFLICT` handle it?
- What is the trade-off between storing `structured_result` in `JSONB` versus normalizing `matched_skills` into separate relational tables?

**Done when:** analyzing the same resume + JD twice returns the cached result with `0` Gemini calls on the second run, token/latency metrics are saved per run, and all tests pass.

---

## Phase V2.2: Idempotency, rate limiting & `LISTEN/NOTIFY`

Upgrade the Phase 6 queue and API edge with primitives that prevent duplicate side effects, runaway LLM spend, and polling waste.

- [ ] **Idempotent writes (`Idempotency-Key`)**
    - [ ] Add an `idempotency_keys` table (`user_id`, `key`, `endpoint`, `request_hash`, `status_code`, `response_body JSONB`, `created_at`)
    - [ ] Accept an `Idempotency-Key` header on `POST /jobs/` and `POST /resume/analyze` (the CLI generates one UUID per command invocation/retry)
    - [ ] Same key + same request hash replays the stored response; same key + different payload returns `409 Conflict`
- [ ] **Per-user rate limiting on expensive endpoints**
    - [ ] Implement a Postgres-backed (or token-bucket) rate limiter keyed by `user_id` on `POST /resume/analyze`
    - [ ] Return `429 Too Many Requests` with a `Retry-After` header when exceeded
- [ ] **Event-driven worker wakeup (`LISTEN/NOTIFY`)**
    - [ ] Emit `NOTIFY task_enqueued` inside the same transaction when inserting into `tasks`
    - [ ] Replace fixed sleep polling in `jubi.worker` with `LISTEN task_enqueued` + a fallback timeout (for scheduled retries and missed notifications)
- [ ] **Correlated structured logging**
    - [ ] Propagate a `correlation_id` (`request_id` → `tasks.correlation_id` → worker log lines) so one `jubi analyze` run can be traced end to end
- [ ] **Tests**
    - [ ] Re-sending `POST /resume/analyze` with the same `Idempotency-Key` enqueues only **one** task and returns the same `task_id`
    - [ ] Re-using an `Idempotency-Key` with a different body returns `409`
    - [ ] Bursting past the limit triggers `429` with `Retry-After`

**Read first**
- [Stripe: Designing robust and predictable APIs with idempotency](https://stripe.com/blog/idempotency)
- [PostgreSQL: `NOTIFY` and `LISTEN`](https://www.postgresql.org/docs/current/sql-notify.html)
- [MDN: `429 Too Many Requests`](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status/429)

**Be able to answer**
- Why isn't `LISTEN/NOTIFY` alone reliable as a message queue, and why do you still need the `tasks` table plus a fallback poll timeout?
- Why store `request_hash` alongside the `Idempotency-Key`?
- How does `Idempotency-Key` differ from the content-addressed `cache_key` in V2.1?

**Done when:** retrying an interrupted `POST /resume/analyze` with the same `Idempotency-Key` creates one task, exceeding the burst limit returns `429`, and the worker wakes immediately on `NOTIFY`.

---

## Phase V2.3: Hybrid resume-to-job matching with `pgvector`

If you maintain multiple tailored resumes (e.g., backend vs. ML infra), embed resumes and job descriptions in Postgres so Jubi can rank the best match *before* calling Gemini.

- [ ] **Enable `pgvector` & embedding storage**
    - [ ] Migration: `CREATE EXTENSION IF NOT EXISTS vector;` and add embedding columns (`VECTOR(...)`) + an HNSW index on `resumes` and `jobs` (or a `job_descriptions` table)
    - [ ] Enqueue an embedding task in the worker whenever a resume is uploaded or a job description is saved
- [ ] **Retrieve & rank (`jubi match`)**
    - [ ] Add `GET /resume/match` (or `POST /resume/match`) that embeds the target JD and ranks the user's resumes by cosine similarity (`<=>`) combined with keyword overlap
    - [ ] Also return the top-k most similar past `jobs` and their final status (`interview`, `offer`, `rejected`)
    - [ ] Add `jubi match <jd.txt>` CLI command so you can pick the top-ranked resume before running `jubi analyze --resume-id <id>`
- [ ] **Tests**
    - [ ] Integration test against Postgres + `pgvector` confirming a backend-focused resume ranks above an unrelated resume for a backend JD

**Read first**
- [pgvector documentation & indexing guide](https://github.com/pgvector/pgvector)
- [Google Gemini API: Embeddings](https://ai.google.dev/gemini-api/docs/embeddings)

**Be able to answer**
- Why use Postgres + `pgvector` instead of adding a standalone vector database like Pinecone or Qdrant at Jubi's scale?
- What is the difference between HNSW and IVFFlat indexes in `pgvector`, and when do you even need an approximate index versus exact sequential scan?
- Why rank resumes with embeddings *first* before running the full Gemini critique?

**Done when:** `jubi match jd.txt` ranks multiple uploaded resumes by similarity and surfaces similar past applications from Postgres.

---

## Phase V2.4: Domain state machine, funnel analytics & stale-job sweeps

Use `jobs`, `status_history`, and `resume_analyses` together to enforce valid workflows and answer real questions about your job search.

- [ ] **Job status state machine**
    - [ ] Define `ALLOWED_TRANSITIONS` (e.g., prevent silent `rejected → applied` or `offer → applied` jumps unless `--force` is passed)
    - [ ] Return `409 Conflict` (or `400`) with an explanatory message on invalid transitions
- [ ] **Pipeline & calibration analytics (`GET /analytics`, `jubi stats`)**
    - [ ] Write SQL queries (CTEs + window functions) computing:
        - [ ] Conversion funnel (`applied → online assessment → interview → offer`)
        - [ ] Median days-to-response per transition using `PERCENTILE_CONT(0.5)`
        - [ ] **LLM calibration check:** interview conversion rate when Gemini predicted `apply = true` vs. `apply = false` (for analyses linked to a `job_id`)
- [ ] **Scheduled stale-application sweep**
    - [ ] Add a periodic worker task (e.g., daily) that finds applications stuck in `applied` older than a configurable threshold (e.g., 14 days) and sends a single batched Discord digest
    - [ ] Record `last_nudged_at` so the worker never spams the same job every day
- [ ] **Tests**
    - [ ] Unit/service tests for valid vs. invalid status transitions (and `--force` override)
    - [ ] Postgres tests for funnel counts, median time-in-stage, and stale-job query filtering

**Read first**
- [PostgreSQL: Window functions](https://www.postgresql.org/docs/current/tutorial-window.html)
- [PostgreSQL: Ordered-set aggregates (`PERCENTILE_CONT`)](https://www.postgresql.org/docs/current/functions-aggregate.html#FUNCTIONS-ORDEREDSET-TABLE)

**Be able to answer**
- How did you compute time spent in each stage from `status_history` in SQL without fetching every row into Python?
- Why track `last_nudged_at` on the database row instead of keeping an in-memory timer in the worker?
- What does comparing Gemini's `apply` flag against real interview outcomes tell you about prompt calibration?

**Done when:** invalid status transitions are rejected cleanly, `jubi stats` outputs real funnel + calibration numbers from Postgres, and the worker emits one digest for stale jobs without repeating daily spam.

---

## Phase V2.5: Offline LLM evaluation harness

Stop editing `prompt.md` by vibe. Build a repeatable evaluation script that measures whether a prompt or model change actually improved output quality.

- [ ] **Golden dataset (`evals/cases.json`)**
    - [ ] Create 10–15 realistic `(resume, job_description, expected_apply, min_match, max_match, required_missing_skills)` test cases covering strong fits, weak fits, and edge cases (e.g., curly braces, sparse text)
- [ ] **Eval runner (`python -m evals.run_eval`)**
    - [ ] Run the prompt against the dataset and score:
        - [ ] JSON schema validity rate
        - [ ] `apply` classification accuracy
        - [ ] `match_score` range compliance & mean absolute error
        - [ ] Recall of `required_missing_skills`
    - [ ] Save eval run summaries with `prompt_version` and `model` so you can compare versions side by side
- [ ] **Tests**
    - [ ] Fast `pytest` unit test running `evals.run_eval` against a deterministic fake `LLM_Client` so the harness itself never breaks in CI

**Read first**
- [Anthropic: Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
- [OpenAI: Evaluation best practices](https://platform.openai.com/docs/guides/evaluation-best-practices)

**Be able to answer**
- Why separate deterministic unit tests (fake `LLM_Client` in CI) from live model evaluations (`evals/run_eval`)?
- How do you prevent overfitting your prompt to a small 15-case golden dataset?
- How can real interview outcomes from `jobs` + `resume_analyses` feed back into your eval set?

**Done when:** `uv run python -m evals.run_eval` prints a versioned scorecard for `prompt.md`, and `uv run pytest` tests the eval scoring logic offline.
