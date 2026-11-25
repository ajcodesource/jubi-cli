from psycopg import Connection


class AuthRepository:
    def __init__(self, db_connection: Connection):
        self.connection = db_connection

    def add_user(self, username: str, api_key: str) -> None:
        with self.connection.transaction(), self.connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO users
                (username, api_key)
                VALUES(%s, %s)
                RETURNING created_on
            """,
                (username, api_key),
            )
            row = cursor.fetchone()
            return row[0] if row else None

        # insert username, hashed password in users table
        # insert api_key and created timestamp in api keys table

    def revoke_api_key(self, username: str, hashed_api: str):
        with self.connection.transaction(), self.connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE users
                SET revoked_on = NOW()
                WHERE api_key = %s AND username = %s
                RETURNING username, api_key, revoked_on
            """,
                (hashed_api, username),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return (row[0], row[1], row[2])

    def get_hashed_api_key(self, username):
        with self.connection.transaction(), self.connection.cursor() as cursor:
            cursor.execute(
                """SELECT api_key, revoked_on FROM users WHERE username = %s""",
                (username,),
            )
            row = cursor.fetchone()
            if not row:
                return ""
            return (row[0], row[1])
