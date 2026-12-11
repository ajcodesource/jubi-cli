from psycopg import Connection


class AuthRepository:
    def __init__(self, db_connection: Connection):
        self.connection = db_connection

    def _get_user_id(self, username, passwd):
        with self.connection.transaction(), self.connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT user_id
                FROM users;
                WHERE username = %s 
                AND password = %s
            """,
                (
                    username,
                    passwd,
                ),
            )

            row = cursor.fetchone()
            if row is None:
                return None
            else:
                return row[0]

    def add_new_api_key(self, username, passwd, api_key):
        user_id = self._get_user_id(username, passwd)
        if not user_id:
            return None
        with self.connection.transaction(), self.connection.cursor() as cursor:
            cursor.execute(
                """
                    INSERT INTO api_keys
                    (user_id, api_key)
                    VALUES(%s, %s)
                    RETURNING created_on
                """,
                (user_id, api_key),
            )
        row = cursor.fetchone()
        if row is None:
            return None
        else:
            return (user_id, row[0])

    def add_user(self, username: str, passwd: str, api_key: str):
        with self.connection.transaction(), self.connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO users
                (username, password)
                VALUES(%s, %s)
                RETURNING user_id
            """,
                (
                    username,
                    passwd,
                ),
            )
            row = cursor.fetchone()
            assert row is not None
            user_id = row[0]

            cursor.execute(
                """
                INSERT INTO api_keys
                (user_id, api_key)
                VALUES(%s, %s)
                RETURNING created_on
            """,
                (user_id, api_key),
            )

            row = cursor.fetchone()
            assert row is not None
            created_on = row[0]

            return (user_id, created_on)

        # insert username, hashed password in users table
        # insert api_key and created timestamp in api keys table

    def revoke_api_key(self, hashed_api: str):
        with self.connection.transaction(), self.connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE api_keys
                SET revoked_on = NOW()
                WHERE api_key = %s AND
                revoked_on IS NULL
                RETURNING revoked_on
            """,
                (hashed_api,),
            )

            row = cursor.fetchone()
            if not row:
                return None
            return row[0]

    def get_hashed_api_key(self, username, passwd: str):
        with self.connection.transaction(), self.connection.cursor() as cursor:
            cursor.execute(
                """SELECT api_key, revoked_on 
                FROM api_keys
                INNER JOIN users on api_keys.user_id = users.user_id
                WHERE users.username = %s 
                AND users.password = %s 
                AND revoked_on IS NULL""",
                (username, passwd),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return (row[0], row[1])

    def get_password_hash(self, username: str):
        with self.connection.transaction(), self.connection.cursor() as cursor:
            cursor.execute(
                """SELECT password 
                FROM users 
                WHERE username = %s 
                """,
                (username,),
            )
            row = cursor.fetchone()

            if not row:
                return None
            return row[0]

    def get_user_by_api_key(self, api_key_hash):
        with self.connection.transaction(), self.connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT user_id, username, password
                FROM users
                INNER JOIN api_keys ON api_keys.user_id = users.user_id
                WHERE api_key = %s
                AND revoked_on IS NULL
                ORDER BY created_on DESC
                """,
                (api_key_hash,),
            )

            users = cursor.fetchone()
            if not users:
                return None
            else:
                return (users[0], users[1], users[2])
