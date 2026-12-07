from fastapi import FastAPI, status
from pydantic import ValidationError
from jubi.api.routes.jobs_route import router as jobs_router
from jubi.api.routes.resume_route import router as resume_router
from dotenv import load_dotenv
from pathlib import Path
import os
from contextlib import asynccontextmanager
from jubi.api.core.repository.database import DatabaseController
from jubi.api.config import config
from psycopg_pool import ConnectionPool


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        settings = config.get_config()
    except ValidationError as e:
        raise SystemExit("Configuration Values Missing") from e
    connection = DatabaseController.get_database(settings.database)
    DatabaseController.init_database(connection)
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
