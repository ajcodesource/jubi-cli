from psycopg import Connection

GET_RESUMES = """
        SELECT resume_id, file_name, uploaded_on
        FROM resumes
        WHERE user_id = %s
"""

GET_RESUME_BY_ID = """
        SELECT resume_id, file_name, uploaded_on
        FROM resumes
        WHERE user_id = %s AND resume_id = %s
"""

ADD_RESUMES = """

INSERT INTO resumes(user_id, file_name, resume_file, resume_text)
VALUES(%s, %s, %s, %s)
RETURNING resume_id

"""

DELETE_RESUME = """DELETE FROM resumes WHERE user_id = %s AND resume_id = %s """


GET_BYTES = """
SELECT resume_file
FROM resumes
WHERE user_id = %s AND resume_id = %s 
"""

GET_RESUMES_BY_DATE = """
        SELECT resume_id, file_name, uploaded_on
        FROM resumes
        WHERE user_id = %s
        ORDER BY uploaded_on DESC
"""


class ResumeRepository:
    def __init__(self, connection: Connection):
        self.db_conn = connection

    def get_resumes(self, user_id: int):
        # Query database and get all rows
        with self.db_conn.transaction(), self.db_conn.cursor() as cursor:
            cursor.execute(GET_RESUMES, (user_id,))
            resumes = cursor.fetchall()
            return resumes

    def add_resume(
        self, user_id: int, file_name: str, file_content: bytes, file_text: str
    ):
        with self.db_conn.transaction(), self.db_conn.cursor() as cursor:
            cursor.execute(ADD_RESUMES, (user_id, file_name, file_content, file_text))
            id = cursor.fetchone()
            assert id is not None
            return id[0]

    def delete_resume(self, user_id: int, resume_id: int) -> bool:
        with self.db_conn.transaction(), self.db_conn.cursor() as cursor:
            cursor.execute(DELETE_RESUME, (user_id, resume_id))
            return cursor.rowcount == 1

    def get_resume_content(self, user_id: int, resume_id: int):
        with self.db_conn.transaction(), self.db_conn.cursor() as cursor:
            cursor.execute(GET_BYTES, (user_id, resume_id))
            content = cursor.fetchone()
            if content is None:
                raise FileNotFoundError
            resume_bytes = content[0]
            return resume_bytes

    def get_resume_by_id(self, user_id: int, resume_id: int):
        with self.db_conn.transaction(), self.db_conn.cursor() as cursor:
            cursor.execute(GET_RESUME_BY_ID, (user_id, resume_id))
            resume = cursor.fetchone()
            if resume is None:
                raise FileNotFoundError
            return resume

    def get_most_recent_resume(self, user_id):
        with self.db_conn.transaction(), self.db_conn.cursor() as cursor:
            cursor.execute(GET_RESUMES_BY_DATE, (user_id,))
            resume = cursor.fetchone()
            if resume is None:
                raise FileNotFoundError
            return resume
