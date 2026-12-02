from jubi.api.core.repository.database import DatabaseController
from datetime import datetime
from psycopg import Connection


class JobRepository(object):
    def __init__(self, db_connection: Connection):

        self.db = db_connection

    def get_status_history(self, job_id: int):
        QUERY = """
                    SELECT name, company, prev_status, new_status, date_change 
                    FROM jobs 
                    INNER JOIN status_history on jobs.job_id = status_history.job_id 
                    WHERE jobs.job_id = %s 
                    ORDER BY status_history.date_change ASC
                """

        with self.db.transaction(), self.db.cursor() as cur:
            cur.execute(QUERY, (job_id,))
            return cur.fetchall()

    def add_job(self, name, company, date_applied, status):

        with self.db.transaction(), self.db.cursor() as cur:
            QUERY1 = """
                        INSERT INTO jobs
                            (name, company, date_applied, status)
                        VALUES (%s, %s, %s, %s)
                        RETURNING job_id
                        """
            QUERY2 = """
                    INSERT INTO status_history(job_id, prev_status, new_status, date_change )
                    VALUES (%s, %s, %s, %s)
            
                    """
            cur.execute(
                QUERY1,
                (name, company, date_applied, status),
            )
            row = cur.fetchone()
            assert row is not None  # RETURNING always gives back the inserted row
            job_id = row[0]
            cur.execute(
                QUERY2,
                (job_id, "", status, date_applied),
            )
            return job_id

    def list_all_jobs(self, filters: list[str]):

        with self.db.cursor() as cursor:
            if not filters:
                cursor.execute(
                    "SELECT job_id, name, company, date_applied, status FROM jobs"
                )
            else:
                cursor.execute(
                    """
                    SELECT job_id, name, company, date_applied, status
                    FROM jobs
                    WHERE status = ANY(%s)
                    """,
                    (list(filters),),
                )
            return cursor.fetchall()

    def delete_job(self, job_id):

        with self.db.transaction(), self.db.cursor() as cursor:
            select = cursor.execute(
                """
                SELECT * FROM jobs WHERE job_id = %s
            
            """,
                (job_id,),
            )
            check = select.fetchall()
            if check == []:
                return 0
            else:
                # status_history rows reference this job, so they have to go first
                cursor.execute(
                    """
                DELETE FROM status_history WHERE job_id = %s
                """,
                    (job_id,),
                )
                cursor.execute(
                    """
                DELETE FROM jobs WHERE job_id = %s
            
            """,
                    (job_id,),
                )
            return cursor.rowcount

    def update_job_status(
        self, job_id: int, new_status: str, date_change: datetime | None = None
    ):

        with self.db.transaction(), self.db.cursor() as cursor:
            cursor.execute(
                """
                SELECT * FROM jobs WHERE job_id = %s
                        
                    """,
                (job_id,),
            )
            jobs = cursor.fetchall()
            if jobs == []:
                return False
            else:
                cursor.execute(
                    """  
                    INSERT INTO status_history(job_id, prev_status, new_status, date_change )
                    VALUES (%s, %s, %s, %s)

                """,
                    (
                        job_id,
                        jobs[0][4],
                        new_status,
                        datetime.now() if date_change is None else date_change,
                    ),
                )
                cursor.execute(
                    """UPDATE jobs SET status = %s WHERE job_id = %s""",
                    (
                        new_status,
                        job_id,
                    ),
                )
                return cursor.rowcount
