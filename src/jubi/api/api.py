from contextlib import asynccontextmanager
from typing import Annotated

import psycopg as postgres
from fastapi import Depends, FastAPI, HTTPException, status
from psycopg_pool import ConnectionPool
from pydantic import ValidationError

from jubi.api.config import config
from jubi.api.core.repository.migrations.runner import MigrationsRunner
from jubi.api.dependencies import get_pool
from jubi.api.exception_handlers import register_exception_handlers
from jubi.api.routes.jobs_route import router as jobs_router
from jubi.api.routes.resume_route import router as resume_router

# How long /health waits for a free pool connection before reporting 503.
# The pool's default wait is 30 s, far longer than a health check should hang.
HEALTH_POOL_TIMEOUT_SECONDS = 2.0


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        settings = config.get_config()
    except ValidationError as e:
        raise SystemExit("Configuration Values Missing") from e

    # get database connection, initialize migration runner and execute
    with postgres.connect(settings.database, autocommit=True) as connection:
        migration_runner = MigrationsRunner(connection)
        migration_runner.execute()

    app.state.conn_pool = ConnectionPool(settings.database)
    yield
    app.state.conn_pool.close()


app = FastAPI(lifespan=lifespan)
app.include_router(jobs_router)
app.include_router(resume_router)
register_exception_handlers(app)


@app.get("/")
async def root():
    return {"message": "Welcome to Jubi"}


# Plain def, not async def: psycopg is synchronous, so FastAPI runs this in a
# thread pool instead of blocking the event loop.
@app.get("/health")
def health(pool: Annotated[ConnectionPool, Depends(get_pool)]):
    # Acquiring the connection is inside the try, so a database that's down
    # (PoolTimeout) gets a 503 too, not only a failing SELECT 1.
    try:
        with pool.connection(timeout=HEALTH_POOL_TIMEOUT_SECONDS) as connection:
            connection.execute("SELECT 1")
    except postgres.Error as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="database unavailable",
        ) from e
    return {"status": "ok"}
