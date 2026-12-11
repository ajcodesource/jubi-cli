from fastapi import FastAPI, status, Security
from fastapi.security import APIKeyHeader
from pydantic import ValidationError
from jubi.api.core.repository.migrations.runner import MigrationsRunner
from jubi.api.routes.jobs_route import router as jobs_router
from jubi.api.routes.resume_route import router as resume_router
import psycopg as postgres
from contextlib import asynccontextmanager
from jubi.api.config import config
from psycopg_pool import ConnectionPool


API_KEY_NAME = "X-API-Key"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        settings = config.get_config()
    except ValidationError as e:
        raise SystemExit("Configuration Values Missing") from e

    # get database connection, initialize migration runner and execute
    connection = postgres.connect(settings.database, autocommit=True)

    migration_runner = MigrationsRunner(connection)
    migration_runner.execute()

    app.state.conn_pool = ConnectionPool(settings.database)
    yield
    app.state.conn_pool.close()


app = FastAPI(lifespan=lifespan)
app.include_router(jobs_router)
app.include_router(resume_router)


@app.get("/")
async def root():
    return {"message": "Welcome to Jubi"}


@app.get("/health")
async def health(status_code=status.HTTP_200_OK):
    return {"status": "ok", "status_code": status_code}
