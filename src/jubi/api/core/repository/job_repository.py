from datetime import datetime

from psycopg import Connection

SELECT_STATUS_HISTORY_BY_JOB = """
            SELECT name, company, prev_status, new_status, date_change 
            FROM jobs 
            INNER JOIN status_history on jobs.job_id = status_history.job_id 
            WHERE jobs.job_id = %s 
              AND jobs.user_id = %s
            ORDER BY status_history.date_change ASC
        """

INSERT_JOB = """
            INSERT INTO jobs
            (user_id, name, company, date_applied, status)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING job_id
        """
INSERT_STATUS_HISTORY = """
        INSERT INTO status_history(job_id, prev_status, new_status, date_change)
        VALUES (%s, %s, %s, %s)

        """

SELECT_JOBS_BY_STATUS = """
            SELECT job_id, name, company, date_applied, status
            FROM jobs
            WHERE user_id = %s
              AND status = ANY(%s)
            """

SELECT_ALL_JOBS = """
                        SELECT job_id, name, company, date_applied, status
                        FROM jobs
                        WHERE user_id = %s
                    """

SELECT_JOB_BY_ID = """SELECT * FROM jobs WHERE job_id = %s AND user_id = %s"""

DELETE_STATUS_HISTORY_BY_JOB = """DELETE FROM status_history WHERE job_id = %s"""

DELETE_JOB_BY_ID = """DELETE FROM jobs WHERE job_id = %s AND user_id = %s"""

UPDATE_JOB_STATUS = """UPDATE jobs SET status = %s WHERE job_id = %s AND user_id = %s"""


class JobRepository:
    def __init__(self, db_connection: Connection):

        self.db = db_connection

    def get_status_history(self, user_id: int, job_id: int):

        with self.db.transaction(), self.db.cursor() as cur:
            cur.execute(SELECT_STATUS_HISTORY_BY_JOB, (job_id, user_id))
            return cur.fetchall()

    def add_job(self, user_id: int, name, company, date_applied, status):

        with self.db.transaction(), self.db.cursor() as cur:
            cur.execute(
                INSERT_JOB,
                (user_id, name, company, date_applied, status),
            )
            row = cur.fetchone()
            assert row is not None  # RETURNING always gives back the inserted row
            job_id = row[0]
            cur.execute(
                INSERT_STATUS_HISTORY,
                (job_id, "", status, date_applied),
            )
            return job_id

    def list_all_jobs(self, user_id: int, filters: list[str]):

        with self.db.cursor() as cursor:
            if not filters:
                cursor.execute(SELECT_ALL_JOBS, (user_id,))
            else:
                cursor.execute(
                    SELECT_JOBS_BY_STATUS,
                    (user_id, list(filters)),
                )
            return cursor.fetchall()

    def delete_job(self, user_id: int, job_id: int):

        with self.db.transaction(), self.db.cursor() as cursor:
            select = cursor.execute(
                SELECT_JOB_BY_ID,
                (job_id, user_id),
            )
            check = select.fetchall()
            if check == []:
                return 0
            else:
                # status_history rows reference this job, so they have to go first
                cursor.execute(
                    DELETE_STATUS_HISTORY_BY_JOB,
                    (job_id,),
                )
                cursor.execute(
                    DELETE_JOB_BY_ID,
                    (job_id, user_id),
                )
            return cursor.rowcount

    def update_job_status(
        self,
        user_id: int,
        job_id: int,
        new_status: str,
        date_change: datetime | None = None,
    ):

        with self.db.transaction(), self.db.cursor() as cursor:
            cursor.execute(
                SELECT_JOB_BY_ID,
                (job_id, user_id),
            )
            jobs = cursor.fetchall()
            if jobs == []:
                return 0
            else:
                cursor.execute(
                    INSERT_STATUS_HISTORY,
                    (
                        job_id,
                        jobs[0][4],
                        new_status,
                        datetime.now() if date_change is None else date_change,
                    ),
                )
                cursor.execute(
                    UPDATE_JOB_STATUS,
                    (
                        new_status,
                        job_id,
                        user_id,
                    ),
                )
                return cursor.rowcount
