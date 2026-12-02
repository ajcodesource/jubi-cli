from dotenv import load_dotenv
import psycopg as postgres
from psycopg import Connection as PGConnection
import os
from pathlib import Path

from jubi.api.config import config

settings = config.get_config()


class DatabaseController:
    @staticmethod
    def _get_env_path():
        return settings.env_dir

    @staticmethod
    def get_database() -> PGConnection:
        return postgres.connect(settings.database, autocommit=True)

    @staticmethod
    def init_database(connect: PGConnection):
        pg_conn = connect
        with pg_conn as conn:
            with conn.transaction(), conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS jobs (
                        job_id SERIAL PRIMARY KEY,
                        name TEXT NOT NULL,
                        company TEXT NOT NULL, 
                        date_applied DATE NOT NULL, 
                        status TEXT NOT NULL
                    );
                """)

                cur.execute("""
                    CREATE TABLE IF NOT EXISTS status_history (
                        transaction_id SERIAL PRIMARY KEY,
                        job_id INT REFERENCES jobs(job_id),
                        prev_status TEXT NOT NULL,
                        new_status TEXT NOT NULL,
                        date_change DATE NOT NULL

                    );
                        """)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS users (
                        user_id SERIAL PRIMARY KEY,
                        username TEXT NOT NULL,
                        password TEXT UNIQUE NOT NULL
                    );
                
                """)

                cur.execute("""
                    CREATE TABLE IF NOT EXISTS api_keys (
                        key_id SERIAL PRIMARY KEY,
                        user_id INT REFERENCES users(user_id),
                        api_key TEXT UNIQUE NOT NULL,
                        created_on TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        revoked_on TIMESTAMPTZ
                    );
                
                """)

    @staticmethod
    def admin_create_tables(connect: PGConnection):
        pg_conn = connect
        cur = pg_conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                job_id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                company TEXT NOT NULL,
                date_applied DATE NOT NULL,
                status TEXT NOT NULL
            );
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS status_history (
                transaction_id SERIAL PRIMARY KEY,
                job_id INT REFERENCES jobs(job_id),
                prev_status TEXT NOT NULL,
                new_status TEXT NOT NULL,
                date_change DATE NOT NULL
            );
        """)
