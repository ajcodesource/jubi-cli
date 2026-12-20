# Jubi: ship list

**Finish line:** the API runs on AWS (EC2 + RDS) behind HTTPS, and the CLI on my laptop talks to it with an API key.

**The first five sections ship v1 without a background worker:** Gemini and Discord calls stay inside the request. Section 6 (a Go worker) comes after the deploy. This file has only what's left, cut down to what shipping needs. [TODO.md](TODO.md) still has the full plan, the reading lists and the interview questions.

| Day | Work |
|---|---|
| Mon 14 | 1. Minimum tests + CI |
| Tue 15 | 2. Auth, steps 1–4 (server side) |
| Wed 16 | 2. Auth, steps 5–8 (ownership, CLI, tests) |
| Thu 17 | 3. Docker on your laptop |
| Fri 18 | 4. AWS (start 4a and the domain on Thu evening, since DNS can take a while) |
| Sat–Sun | 5. README + buffer |

If a day runs over, push everything after it back a day. Don't add scope to catch up.

---

## 1. Minimum tests + CI (Mon)

- [x] In `tests/conftest.py`, remove `autouse=True` from `use_database`. Every DB test already asks for `connection` or `use_database`, so after this the API and CLI tests run without Postgres. Run the whole suite to confirm.
- [x] `tests/test_api.py`: the tests in the scaffold
- [x] `tests/test_commands.py`: the tests in the scaffold (skip the auth ones until section 2)
- [x] Fix these known bugs. The tests will hit some of them:
    - [x] `controller.uploadResume` sends the file in the form field `file`, but the route's parameter is `resume`, so the API returns 422
    - [x] `upload_resume` saves `resume.file.name` (the temp file) instead of the uploaded file's name, `resume.filename`
    - [x] `jubi resumes` does `resume.resume_id`, but the JSON gives it dicts, not models
    - [x] `/resume/analyze` with no `resume_id` uses id 1, not the user's newest resume
- [x] `uv run ruff check --fix src tests`
- [x] **CI:** `.github/workflows/ci.yml` runs checkout, install uv, `uv sync`, `uv run ruff check`, then `uv run pytest`, with a `postgres` service container
    - [x] CI has no `.env`, and `Settings` needs `WEBHOOK`, `DATABASE`, `TESTDATABASE` and `GEMINI_API`. Set them under `env:` in the workflow: dummy values for the webhook and the Gemini key, and point `TESTDATABASE` at the service container. Its database name must contain `test`, or the fixture's guard refuses to run.

**Done when:** CI is green on a push.

---

## 2. Authentication (Tue–Wed)

**What you already have:** `users` and `api_keys` tables, an `AuthService`, a `get_user_id` dependency on the resume routes, and `user_id` on `resumes`.

**What's missing:**
- The jobs routes are open to anyone.
- Jobs have no owner.
- A request with no key gets a 500.
- Passwords are hashed with SHA-256.
- The only way to create a user is a public sign-up route, and it isn't even mounted.
- The CLI sends no key.

**Decision: no password endpoint on the internet.** You create users and keys with an admin command that you run on the server. `jubi login` just saves the API URL and your key on your laptop.
- *Why:* a public sign-up route lets strangers make accounts and spend your Gemini quota. A public login route can be brute-forced, so it would need rate limiting. Without either, the only thing the internet can do is send a key and get a 401.
- *Later (v2):* a login route that trades a username and password for a key.

Do the steps in order. Each one ends with something you can run.

### Step 1: a missing key gets 401, not 500
- [x] In `dependencies.py`, rename `get_user_id` to `get_current_user`. If `api_key` is `None`, raise `JubiAuthenticationError` before calling the service. The existing exception handler already turns that into 401 "Invalid credentials".
- [x] A missing, unknown or revoked key all get the same 401 body.
- [x] Delete `API_KEY_NAME` and `api_key_header` from `api.py`. `dependencies.py` has its own.
- **Run:** `curl -i localhost:8000/resume/` returns 401.

### Step 2: protect the routers
- [x] Pass `dependencies=[Depends(get_current_user)]` to the jobs `APIRouter(...)` and the resume `APIRouter(...)`. `/` and `/health` stay on `app`, unprotected.
- [x] Why put it on the router when the routes also take `user_id`? Because a route someone adds later without that parameter is still protected. FastAPI caches a dependency for the length of a request, so the key is still looked up only once.
- **Run:** `curl -i localhost:8000/jobs/` returns 401. Add `-H "X-API-Key: <key>"` and it returns 200.

### Step 3: slim `AuthService` down to the admin flow, with argon2 for passwords
- [x] `uv add argon2-cffi`. Hash passwords with `PasswordHasher().hash(...)`. Keep SHA-256 for API keys.
- [x] `AuthService` keeps three methods:
    - `add_user(username, password)`: hash the password with argon2, create the user and their first key in one transaction, and return the plaintext key once
    - `rotate_key(username)`: revoke **all** of the user's active keys, insert a new one in the same transaction, and return it once
    - `get_user_by_API_key(api_key)`: unchanged
- [x] Delete `authorize_user`, `generate_new_user_key` and `revoke_API_key`, and the repository code only they use: `SELECT_USER_ID`, `SELECT_ACTIVE_API_KEY`, `add_new_api_key` and `get_hashed_api_key`. All of these look users up with `WHERE password = %s`, which can't work with argon2: its hashes are salted, so the same password hashes differently every time.
- [x] The repository needs: look up a `user_id` by username, insert a key for a `user_id`, and revoke every active key for a `user_id`.
- [x] Update `tests/test_auth.py` to match: `add_user` returns a key that `get_user_by_API_key` accepts, the old key is rejected after `rotate_key`, and a duplicate username raises `UserAlreadyExistsError`.
- [x] Users already in your dev database have SHA-256 hashes. Delete them and recreate them in step 4.

### Step 4: admin command
- [x] `src/jubi/admin.py` is a click group with three commands:
    - `migrate`: runs `MigrationsRunner` against `Settings.database`. This is the explicit, by-hand way to migrate. Use it on a fresh local database before the API has ever started.
    - `create-user`: prompts for a username and a password (hidden, asked twice) and prints the key once
    - `rotate-key USERNAME`: prints the new key once
- [x] `create-user` and `rotate-key` do **not** run migrations. In production the API container migrates when it starts, so you run them after `docker compose up -d`. If the tables are missing, catch the error and print "Run `jubi-admin migrate` first."
- [x] Each command opens its own connection from `Settings.database` and builds `AuthRepository` and `AuthService` directly. No FastAPI, and no HTTP: it talks to Postgres.
- [x] Remove the unused `from jubi.client import cmd` import from `admin.py`. The admin tool must not depend on client code.
- [x] Add `jubi-admin = "jubi.admin:cli"` under `[project.scripts]`. On the server you'll run it as `docker compose exec api jubi-admin create-user`.
- [x] Delete `routes/auth_route.py`, the unused public sign-up route.
- **Run:** `uv run jubi-admin create-user`, then `curl` `/jobs/` with the printed key returns 200.

### Step 5: give jobs an owner
- [x] Wipe the jobs in your local database by hand: `TRUNCATE status_history, jobs;`. Production starts empty, so there's nothing to keep.
- [x] Add migration `006`: `ALTER TABLE jobs ADD COLUMN user_id INT NOT NULL REFERENCES users(user_id)`, and make `resumes.user_id` `NOT NULL` too. It's one file, so it runs in one transaction.
- [x] In `job_repository.py`, every method takes `user_id`:
    - `INSERT` writes it
    - every `SELECT`, `UPDATE` and `DELETE` adds `AND user_id = %s`
    - status history joins `jobs` and filters on `jobs.user_id`
- [x] `JobService` passes `user_id` through. Every jobs route takes `user_id: Annotated[int, Depends(get_current_user)]` and hands it to the service.
- [x] You don't need any new 404 code. A `DELETE` or `PATCH` on another user's job matches 0 rows, so the route's existing 404 fires. History finds no rows, so it 404s as well. "Not yours" and "doesn't exist" look the same from outside, and that's the point (this is why it's a 404 and not a 403).
- [x] Update `test_repositories.py` and `test_services.py` for the new `user_id` parameter. conftest already has `user_id` and `other_user_id` fixtures.

### Step 6: CLI config and `jubi login`
- [x] `src/jubi/client/config.py` has `load()` and `save(api_url, api_key)`. They read and write JSON at `platformdirs.user_config_path("jubi") / "config.json"`. Create the folder if needed, and `chmod` the file to `0o600`.
- [x] The API URL comes from `JUBI_API_URL` if it's set, then the config file, then `http://127.0.0.1:8000`.
- [x] Rewrite `auth_cmd.login`. It takes no arguments, prompts for the API URL (defaulting to the current one) and the key (`hide_input=True`), saves both, then calls `GET /jobs/` and says whether the key works.
- [x] Register it with `cli.add_command(login)`, and delete the empty `auth` group in `main.py`.

### Step 7: `controller.py` sends the key
- [x] Add one private helper, for example `_request(method, path, **kwargs)`. It builds the URL from the config, adds the `X-API-Key` header and sets a timeout. Use about 10 s, but give `analyze` about 120 s, because Gemini still runs inside the request. Every controller function goes through it, and every hardcoded `http://127.0.0.1:8000` goes away.
- [x] If no key is saved yet, stop with "Run `jubi login` first".
- [x] In `cmd.py`, a 401 response prints "Your API key was rejected. Run `jubi login`." Put that check in one place, such as a shared `_check(res)` helper, not in every command.

### Step 8: auth tests (the minimum)
- [x] `test_api.py`: `Test_Auth` (no key → 401, wrong key → 401)
- [x] `test_repositories.py`: with two users, user B's job list doesn't include user A's jobs, and B's update and delete of A's job both return 0
- [x] `test_commands.py`: `Test_Login` (saves the config, and a 401 says to run `jubi login`)

### Step 9: decouple the client from the server code
Do this while you're rewriting `controller.py` in step 7. The goal is that `jubi` (the laptop CLI) imports nothing from `jubi.api`, and talks to the server only over HTTP.
- [x] `controller.postJob` sends a plain dict (`name`, `company`, `date_applied`, `status`) and no longer calls `Job.convert`. The server validates, and the CLI shows the 400 it gets back. This also covers the "server is the single source of truth" item in TODO.md's small fixes.
- [x] `cmd.list_jobs` parses the JSON as plain dicts and prints from them. The `--status` choices stay a constant in `cmd.py`, including the `oa` → `online assessment` mapping. Remove `Job` and `JobStatus` from the imports.
- [x] `controller.getAnalysis` builds its payload dict directly: `{"job_description": ..., "resume_id": ...}`. Remove the `ResumeAnalysisRequest` import.
- [x] Remove the `JobValidationError` imports from `cmd.py` and `controller.py`, along with the `except JobValidationError` in `add`.
- [x] A test in `test_commands.py` that guards the boundary. Run it in a fresh interpreter, so other tests' imports don't count:
  `subprocess.run([sys.executable, "-c", "import sys, jubi.main; assert not any(m.startswith('jubi.api') for m in sys.modules)"], check=True)`
- [x] Update the `add` and `list` tests if their fake responses or expected output changed.
- **Run:** `grep -rn "jubi.api\|jubi.exceptions" src/jubi/client src/jubi/main.py` finds nothing, and the new test passes.

**Done when:**
- With the API running locally, `jubi login` and every command work.
- `curl` with no key gets 401 everywhere except `/` and `/health`.
- A second user made with `jubi-admin` sees none of your jobs.

---

## 3. Docker on your laptop (Thu)

- [x] **Split the dependencies in `pyproject.toml`** (do this first, because the Dockerfile depends on it)
    - [x] `dependencies` keeps only what the CLI needs: `requests`, `click`, `platformdirs` and `pyfiglet`. Check that `import jubi.main` still works in a clean environment, and drop `rich-click` if nothing imports it.
    - [x] `[project.optional-dependencies] server = [...]` gets everything else: `fastapi[standard]`, `psycopg[binary,pool]`, `pypdf`, `google-genai`, `argon2-cffi`, `pydantic-settings`, `python-multipart`, and so on. Check `uv sync --extra server` and `uv run pytest` still work.
    - [x] Move `fpdf2` to the `dev` dependency group (only the tests use it). Check that `python-dotenv` is still used, and remove it if not.
    - [x] On your laptop, `uv tool install .` now installs only the client packages. The Dockerfile uses `uv sync --extra server`.
- [x] A `Dockerfile`: multi-stage, built with uv. It runs the API with `fastapi run` or `uvicorn jubi.api.api:app --host 0.0.0.0 --port 8000`.
- [x] A `.dockerignore` that leaves out `.env`, `.venv`, `.git`, `scratch` and the caches
- [ ] `docker-compose.yml` with `api` and a local `postgres`, using `env_file: .env`. Inside Compose, `DATABASE` points at the host `postgres`, not `localhost`.
- [x] `/health` runs `SELECT 1` through the pool and returns 503 if that fails. Remove its `status_code` parameter (FastAPI treats it as a query parameter). Use `/health` as the Compose `healthcheck`.
- [x] In `lifespan`, the connection used for migrations is never closed. Open it with `with`.
- [ ] Run the whole flow against the containers:
    1. `docker compose exec api jubi-admin create-user`
    2. `jubi login`
    3. `add`, `list`, `history`, `update`, `delete`
    4. `upload`, `resumes`, `analyze`, and check that the Discord message arrives

**Done when:** that flow works against the containers.

---

## 4. AWS (Fri)

**Setup:** one EC2 instance runs Docker Compose with two containers (`api` and `caddy`), and the database is **RDS for PostgreSQL**.
- **EC2:** it's a plain VM, so you see the parts a managed platform hides: ports, TLS, restarts, logs.
- **RDS:** AWS handles backups and patching. No data lives on the instance, so you can throw the instance away and rebuild it.
- **Caddy:** free, automatic HTTPS. The API key travels in a header, so plain HTTP would leak it.

```text
laptop ──HTTPS──► Caddy :443 ──► api :8000 ──TLS──► RDS Postgres :5432
                  └──────── EC2 (sg: jubi-web) ───┘      (sg: jubi-db, private)
```

### 4a. Account and network (do these first)
- [ ] **Lock down the account.**
    - [ ] Turn on MFA for the root user.
    - [ ] Create an everyday admin login (IAM Identity Center, or an IAM user with MFA). Stop using root after this.
- [ ] **Set a budget alert before you create anything** (about $10 a month) in AWS Budgets.
- [ ] Check what the free tier covers for your account right now. Newer accounts get credits instead of the old 12-month free tier, so confirm which instance and database sizes are included.
- [ ] Pick one region and keep everything in it.
- [ ] Tag every resource `project=jubi`. AWS has no "delete this whole group" button like Azure, so the tag is how you'll find everything at teardown.
- [ ] Security group `jubi-web` (for the instance):
    - port 22 from **your IP only**
    - ports 80 and 443 from anywhere
- [ ] Security group `jubi-db` (for the database): port 5432 allowed only from the security group `jubi-web`, not from an IP address. That way, only the instance can reach Postgres, even if the instance's IP changes.

### 4b. Database (RDS)
- [ ] RDS PostgreSQL, the smallest burstable size your free tier covers (e.g. `db.t4g.micro`)
    - [ ] Single-AZ, 20 GB storage, **Public access: No**, same VPC as the instance, security group `jubi-db`
    - [ ] Leave out the paid extras (Performance Insights retention beyond the free amount, Enhanced Monitoring, Multi-AZ)
    - [ ] Shortcut: the RDS console's "Connect to an EC2 compute resource" option can create the security group rules for you. If you use it, check afterwards what it created.
- [ ] Once the instance exists (4c), connect from it. You don't need to install psql:
  `docker run --rm -it postgres:17 psql "host=<rds-endpoint> user=postgres dbname=postgres sslmode=require"`
- [ ] Create a `jubi` database and an app user that isn't the master user. Give the app user only what it needs on `jubi`.

### 4c. Server (EC2)
- [ ] Ubuntu LTS, the smallest size your free tier covers (`t4g.micro` is ARM, `t3.micro` is x86), 20 GB gp3 disk, a key pair, security group `jubi-web`
- [ ] Give it an **Elastic IP**, so the address survives a stop and start. Public IPv4 addresses are billed hourly, and an Elastic IP costs money even while it's detached, so release it when you tear down.
- [ ] **A domain name.** Let's Encrypt won't issue certificates for EC2's `*.amazonaws.com` hostnames, so you need your own name pointing at the Elastic IP. Pick one:
    - free: a DuckDNS subdomain
    - about $10–15 a year: your own domain, with an `A` record at the registrar. This looks better on a resume. You don't need a Route 53 hosted zone.
- [ ] Install Docker Engine and the Compose plugin (from Docker's Ubuntu instructions), and add `ubuntu` to the `docker` group.
- [ ] Add a 1–2 GB swap file. A micro instance has 1 GB of RAM, and `docker build` can get killed for running out of memory.
- [ ] Clone the repo onto the instance and build there. The image is then built for the instance's CPU type: ARM on `t4g`, x86 on `t3`.

### 4d. Ship it
- [ ] A production Compose file with `api` and `caddy` (no local Postgres), and `restart: unless-stopped` on each
    - [ ] Give Caddy a named volume for `/data`. That's where it keeps its certificates. Without the volume, every container rebuild requests new certificates and can hit Let's Encrypt's rate limits.
- [ ] A `Caddyfile`: `<your domain> { reverse_proxy api:8000 }`, plus a request body size limit a little over 2 MB
- [ ] A `.env` on the instance with `chmod 600`, never committed. `DATABASE` is the RDS endpoint, with the app user and `sslmode=require`.
- [ ] `docker compose up -d`. The migrations run when the API starts. Then `docker compose exec api jubi-admin create-user`.
- [ ] On your laptop: `jubi login` with `https://<your domain>` and the new key, then run the full flow
- [ ] `sudo reboot` the instance. Check that Docker starts at boot (`systemctl is-enabled docker`) and that both containers come back up.
- [ ] A short "Deploying" section in the README:
    - how to ship a new version: `git pull && docker compose up -d --build`
    - how to read the logs
    - how to roll back
    - how to tear everything down (4e)

### 4e. Teardown checklist (write it now, use it later)
- [ ] Terminate the EC2 instance
- [ ] Delete the RDS instance (take a final snapshot only if you want to keep the data)
- [ ] **Release the Elastic IP.** A detached one keeps billing.
- [ ] Delete the security groups and the key pair
- [ ] Check Billing a couple of days later, and search for the `project=jubi` tag to confirm nothing is left

**Read first**
- [AWS Free Tier](https://aws.amazon.com/free/) and [Creating a budget](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-create.html)
- [Get started with Amazon EC2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/EC2_GetStarted.html)
- [Creating and connecting to a PostgreSQL DB instance](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/CHAP_GettingStarted.CreatingConnecting.PostgreSQL.html)
- [VPC security groups](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-security-groups.html)
- [Docker Engine: Install on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [Caddy: Reverse proxy quick-start](https://caddyserver.com/docs/quick-starts/reverse-proxy) and [Automatic HTTPS](https://caddyserver.com/docs/automatic-https)

**Be able to answer**
- Trace one HTTPS request from your laptop to Postgres and back. Where does TLS end, and is the hop to RDS encrypted too?
- Why does `jubi-db` allow traffic from a security group instead of an IP address?
- Why is RDS not publicly accessible, and how would you reach it from your laptop if you had to? (Hint: an SSH tunnel through the instance.)
- Where do the secrets live, and who can read them?

**Done when (the finish line):** from your laptop, over HTTPS, you can add and update jobs, upload a resume and get its analysis in Discord, and it all still works after the instance reboots.

---

## 5. README and wrap-up (weekend)

- [ ] README
    - [ ] What Jubi does, in two sentences
    - [ ] How to install it and run `jubi login`
    - [ ] A command reference
    - [ ] How to run it locally with Compose
    - [ ] The CI badge
- [ ] Update `img/Jubi.png`: CLI → Caddy (HTTPS) → API on EC2 → RDS Postgres, plus Gemini and Discord
- [ ] `DESIGN.md`: a few lines for each decision and its trade-off
    - thin CLI
    - DI and fakes for tests
    - one error shape through exception handlers
    - the migrations runner
    - SHA-256 for keys vs argon2 for passwords
    - no password endpoint on the internet
    - 404 rather than 403 for other users' data
    - EC2 + RDS + Caddy, instead of a managed platform like App Runner or ECS
- [ ] In `DESIGN.md`, "What I'd do next": the background worker (section 6, in Go). Gemini runs inside the request today, so `analyze` blocks and a failure isn't retried. That makes a good interview talking point.
- [ ] 2–3 resume bullets
- [ ] Decide whether to keep it running (and keep the budget alert) or tear it down with the 4e checklist

---

## 6. Background worker in Go (after the deploy)

**Start this only after section 5 is done.** Python v1 ships first, with `analyze` running inside the request. Then this phase moves it out. It's roughly a week of work, and it's the first time you'll write Go, so don't promise a date.

**The idea:** the API writes a row to a `tasks` table and returns `202` with a task id. A separate Go process claims tasks with `FOR UPDATE SKIP LOCKED`, runs Gemini, posts the result to Discord, and records the outcome. The Python migrations still own the schema. **The `tasks` table is the only contract between the two programs.**

```text
jubi analyze ─► POST /resume/analyze ─► INSERT task (queued) ─► 202 {task_id}      (Python)

worker (Go): claim ─► read resume_text from Postgres ─► Gemini ─► Discord ─► mark succeeded

jubi task <id> ─► GET /tasks/{id} ─► status + result                               (Python)
```

**Scope (keep it small):** one task kind, `analyze_resume`. Gemini and the Discord post both happen inside that handler. The "job added" Discord message stays inline in `POST /jobs/`. The design questions (why a Postgres queue, why not `BackgroundTasks`, retries, at-least-once) are in [TODO.md](TODO.md) Phase 6a. Answer them in `DESIGN.md`.

Do the steps in order. Each one ends with something you can run.

### Step 1: the Python side (API, table, CLI)
- [ ] Migration (next number): the `tasks` table. Columns you need: owner (`user_id`), `kind`, `payload` (`JSONB`), `status` with a `CHECK` (queued, running, succeeded, failed), `attempts`, `max_attempts`, `run_after`, `locked_at`, `last_error`, `result` (`JSONB`), created/updated timestamps. Add a partial index on `run_after WHERE status = 'queued'`.
- [ ] `TaskRepository` with `enqueue` and `get(task_id, user_id)`. The worker does the claiming, so Python doesn't need `claim_next`.
- [ ] `POST /resume/analyze` checks the resume belongs to the user, enqueues `{resume_id, job_description}`, and returns `202 {"task_id": ...}`. It no longer calls Gemini or Discord.
- [ ] `GET /tasks/{task_id}` returns the status, plus the result or the error. Another user's task is a 404, like jobs.
- [ ] Remove `notification_sent` from the analyze response and from the CLI. Delivery is the worker's job now.
- [ ] CLI: `jubi analyze` prints the task id and polls `GET /tasks/{id}` until it finishes (with a timeout and a `--no-wait` flag). `jubi task <id>` shows one later.
- [ ] Update the tests you wrote for analyze (API and CLI).
- **Run:** `jubi analyze job.txt --no-wait` prints a task id, and the row sits in `tasks` as `queued`.

### Step 2: the Go skeleton
- [ ] `worker/` at the repo root: `go mod init`, then `cmd/worker/main.go` and `internal/{queue,handlers,llm,discord,config}`
- [ ] `config` reads the env vars the Python app already uses (`DATABASE`, `GEMINI_API`, `WEBHOOK`) plus `POLL_INTERVAL` and `CONCURRENCY`. Fail at startup if one is missing, like `Settings` does.
- [ ] Connect with `pgxpool`. `main` pings the database and logs "worker started".
- **Run:** `go run ./cmd/worker` connects and logs.

### Step 3: claim a task
- [ ] `queue.Claim(ctx)`: one short transaction that selects the oldest runnable task with `FOR UPDATE SKIP LOCKED`, sets it to `running`, adds 1 to `attempts`, and sets `locked_at`. A task is runnable if it's `queued` and `run_after <= now()`, **or** it's `running` and `locked_at` is older than a timeout (the stuck-task rule). Return `nil` when the queue is empty.
- [ ] `MarkSucceeded(id, result)` and `MarkFailed(id, err, retryAt)`.
- [ ] **Test first** (a Go test against the test database): two goroutines call `Claim` at the same time and get *different* tasks.
- **Run:** enqueue two tasks from Python. Your Go test passes.

### Step 4: the handler
- [ ] Read `resume_text` from the `resumes` table by `(user_id, resume_id)`. The Go worker doesn't parse PDFs.
- [ ] `llm` package: call Gemini with the job description and resume text, with structured output matching `ResumeModelResponse` (`match_percent`, `apply`, `analysis`). Copy `prompt.md` into the worker and load it with `//go:embed`. Both copies must match, so note in `DESIGN.md` that they're duplicated.
- [ ] `discord` package: POST the analysis to the webhook.
- [ ] Put `llm` and `discord` behind small interfaces, so tests can pass fakes.
- **Run:** with the API and one worker running, `jubi analyze job.txt` creates a task, and the Discord message arrives.

### Step 5: concurrency and shutdown
- [ ] Start `CONCURRENCY` goroutines, each looping: claim, run, record; sleep for `POLL_INTERVAL` when the queue is empty.
- [ ] `signal.NotifyContext` for SIGTERM and SIGINT. On cancel, stop claiming, let in-flight tasks finish (a `sync.WaitGroup`), then exit. `docker stop` sends SIGKILL after 10 seconds, so keep the Gemini call's timeout under that, or set `stop_grace_period`.
- [ ] A per-task `context.WithTimeout` around the Gemini call, so one hung request can't block a goroutine forever.
- **Run:** enqueue 5 tasks with `CONCURRENCY=3` and watch the logs: 3 at a time. Send Ctrl-C mid-task and check that it finishes first.

### Step 6: retries
- [ ] Classify errors: **retry** Gemini 429 and 5xx, timeouts and network errors. **Fail at once** for a missing resume, bad input or a 4xx that isn't 429.
- [ ] On a retryable error: `run_after = now() + backoff`, exponential with jitter. After `max_attempts`, set `failed` and keep `last_error`.
- [ ] Log task id, attempt, outcome and duration for every run.
- **Run:** point the worker at a bad Gemini key (permanent) and then at a closed port (retryable). Check the status, the attempts and the gaps in `tasks`.

### Step 7: Go tests (the minimum)
- [ ] Table-driven test for the backoff function (it grows, stays under a cap, and has jitter)
- [ ] Table-driven test for the error classifier
- [ ] A handler test with a fake `llm` and a fake Discord server (`httptest.NewServer`): success, and Gemini failing
- [ ] The concurrent-claim test from step 3

### Step 8: deploy
- [ ] `worker/Dockerfile`: multi-stage, `CGO_ENABLED=0`, small final image
- [ ] Add a `worker` service to both Compose files, with `restart: unless-stopped`, the same `env_file`, and a `stop_grace_period`. Build it on the instance, so it matches the CPU (ARM on `t4g`).
- [ ] CI: add `go vet` and `go test ./...` against the Postgres service container
- [ ] Reboot the instance. `analyze` should still work, and a task enqueued while the worker is down should finish once it's back up.

### Step 9: write it up
- [ ] `DESIGN.md`: why a Postgres queue, why Go for the worker, the `tasks` table as the contract, at-least-once and where a duplicate Discord message could come from, and the duplicated prompt
- [ ] README: how to run the worker locally, and the diagram with the worker and the `tasks` table
- [ ] Replace the "What I'd do next" note in `DESIGN.md` with what you built, and what's still missing

**Read first**
- [A Tour of Go](https://go.dev/tour/) (do it in a day, then stop) and [Effective Go](https://go.dev/doc/effective_go)
- [Go by Example: Worker pools](https://gobyexample.com/worker-pools) and [signal.NotifyContext](https://pkg.go.dev/os/signal#NotifyContext)
- [Go blog: Go Concurrency Patterns: Context](https://go.dev/blog/context)
- [pgx](https://pkg.go.dev/github.com/jackc/pgx/v5) and [pgxpool](https://pkg.go.dev/github.com/jackc/pgx/v5/pgxpool)
- [Google Gen AI SDK for Go](https://pkg.go.dev/google.golang.org/genai)
- The Postgres queue reading in [TODO.md](TODO.md) Phase 6: `SKIP LOCKED`, Brandur on queues, and the AWS article on retries with jitter

**Be able to answer**
- Walk through what happens when two workers (or two goroutines) poll at the same moment.
- Why does the claim need its own short transaction, separate from the Gemini call?
- Why is this concurrency needed for I/O-bound work, and what would a Python worker have needed?
- What does "at least once" mean here, and where could a duplicate come from?
- What's the contract between the Python API and the Go worker, and what breaks if one side changes it?

**Done when:** with the API and the worker running, `jubi analyze job.txt` returns a task id at once and shows the result later; killing the worker mid-task and restarting it still finishes the task; a task that keeps failing with a retryable error ends as `failed` after the attempt limit, with growing gaps; and `docker stop` on the worker lets the in-flight task finish.

---

## Cut (later, or never)

- Moving the "job added" Discord message to the queue (section 6 only moves `analyze`)
- `GET /jobs/` with a `response_model` and `job_id`, and history at `/jobs/{job_id}/history`
- Splitting the CLI and the server into two packages with a uv workspace (section 3's extras get you most of the benefit)
- Key rotate and revoke routes, a password login route, and `jubi login` with a username and password
- Deploying from GitHub Actions
- The "Small fixes" list and Version 2 in TODO.md
