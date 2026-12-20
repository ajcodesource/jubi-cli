from datetime import datetime

import psycopg
import pytest
from fpdf import FPDF

from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.api.core.repository.job_repository import JobRepository
from jubi.api.core.repository.resume_repository import ResumeRepository


def create_fake_resume() -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=16)

    # Add a centered title
    pdf.cell(
        w=0,
        h=10,
        text="Hello, World!",
        new_x="LMARGIN",
        new_y="NEXT",
        align="C",
    )

    # Add body text
    pdf.set_font("Helvetica", size=12)
    pdf.multi_cell(
        w=0,
        h=8,
        text="This is a test resume. Perform your analysis as if this were a standard software engineering resume",
    )

    return bytes(pdf.output())


class TestDatabase:
    def test_migration_runner(self, use_database):
        db_connection = psycopg.connect(use_database)
        result_jobs = db_connection.execute("""
        SELECT EXISTS(
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'public'
            AND table_name = 'jobs'
        );
        """).fetchone()

        result_users = db_connection.execute("""
                SELECT EXISTS(
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                    AND table_name = 'users'
                );
                """).fetchone()
        result_api_keys = db_connection.execute("""
                SELECT EXISTS(
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                    AND table_name = 'api_keys'
                );
                """).fetchone()
        result_history = db_connection.execute("""
                        SELECT EXISTS(
                            SELECT 1
                            FROM information_schema.tables
                            WHERE table_schema = 'public'
                            AND table_name = 'status_history'
                        );
                        """).fetchone()
        result_migration = db_connection.execute("""
                    SELECT EXISTS(
                        SELECT 1
                        FROM information_schema.tables
                        WHERE table_schema = 'public'
                        AND table_name = 'schema_migration'
                        AND table_type = 'BASE TABLE'
                            );
                                """).fetchone()
        result_resumes = db_connection.execute("""
                SELECT EXISTS(
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                    AND table_name = 'resumes'
                );
                """).fetchone()

        assert result_resumes is not None
        assert result_users is not None
        assert result_api_keys is not None
        assert result_history is not None
        assert result_migration is not None
        assert result_jobs is not None
        assert [
            result_users[0],
            result_api_keys[0],
            result_jobs[0],
            result_history[0],
            result_migration[0],
            result_resumes[0],
        ] == ([True] * 6)


class TestJobRepository:
    def test_status_history_unknown_id_returns_empty_array(self, connection, user_id):
        repo = JobRepository(connection)

        name, company, date_app, status = (
            "Software Engineer",
            "Microsoft",
            datetime(2026, 12, 1),
            "applied",
        )

        repo.add_job(user_id, name, company, date_app, status)

        assert repo.get_status_history(user_id, 67) == []

    def test_status_history_rows_returned_oldest_first(self, connection, user_id):
        repo = JobRepository(connection)

        name, company, date_app, status = (
            "Software Engineer",
            "WSF Productions, LLC",
            datetime(2026, 12, 1),
            "applied",
        )

        repo.add_job(user_id, name, company, date_app, status)
        repo.update_job_status(user_id, 1, "rejected", datetime(2026, 12, 2))
        status_history = repo.get_status_history(user_id, 1)
        print(status_history)
        _, _, _, _, date_change_1 = status_history[0]
        _, _, _, _, date_change_2 = status_history[1]

        assert date_change_1 < date_change_2

    def test_status_history_add_job_adds_empty_prev(self, connection, user_id):
        repo = JobRepository(connection)

        name, company, date_app, status = (
            "Software Engineer - Robotics",
            "Eggman Empire, Inc.",
            datetime(2026, 12, 1),
            "applied",
        )
        repo.add_job(user_id, name, company, date_app, status)
        status_history_egg = repo.get_status_history(user_id, 1)[0]
        _, egg_company, prev, _, _ = status_history_egg

        assert "Eggman Empire, Inc." == egg_company
        assert prev == ""

    def test_status_history_update_job_adds_correct_status(self, connection, user_id):
        repo = JobRepository(connection)

        name, company, date_app, status = (
            "Software Engineer - Robotics",
            "Eggman Empire, Inc.",
            datetime(2026, 12, 1),
            "applied",
        )
        repo.add_job(user_id, name, company, date_app, status)
        repo.update_job_status(user_id, 1, "rejected", datetime(2026, 12, 2))
        status_history = repo.get_status_history(user_id, 1)[1]
        _, egg_company, prev, new_stat, _ = status_history

        assert "Eggman Empire, Inc." == egg_company
        assert prev == "applied"
        assert new_stat == "rejected"


class TestJobOwnership:
    """User A owns a job. User B can't see, update or delete it."""

    @pytest.fixture
    def repo(self, connection) -> JobRepository:
        return JobRepository(connection)

    @pytest.fixture
    def job_a(self, repo, user_id) -> int:
        return repo.add_job(
            user_id, "Software Engineer", "Acme", datetime(2026, 12, 1), "applied"
        )

    def test_list_excludes_other_users_jobs(
        self, repo, user_id, other_user_id, job_a
    ):
        job_b = repo.add_job(
            other_user_id, "Data Engineer", "Globex", datetime(2026, 12, 2), "applied"
        )

        b_ids = [row[0] for row in repo.list_all_jobs(other_user_id, [])]
        a_ids = [row[0] for row in repo.list_all_jobs(user_id, [])]

        assert b_ids == [job_b]
        assert a_ids == [job_a]

    def test_list_with_filter_excludes_other_users_jobs(
        self, repo, other_user_id, job_a
    ):
        assert repo.list_all_jobs(other_user_id, ["applied"]) == []

    def test_update_other_users_job_returns_0(
        self, repo, user_id, other_user_id, job_a
    ):
        assert repo.update_job_status(other_user_id, job_a, "rejected") == 0

        # A's job and its history are untouched
        assert repo.list_all_jobs(user_id, [])[0][4] == "applied"
        assert len(repo.get_status_history(user_id, job_a)) == 1

    def test_delete_other_users_job_returns_0(
        self, repo, user_id, other_user_id, job_a
    ):
        assert repo.delete_job(other_user_id, job_a) == 0

        # A's job and its history are still there
        assert [row[0] for row in repo.list_all_jobs(user_id, [])] == [job_a]
        assert len(repo.get_status_history(user_id, job_a)) == 1

    def test_history_of_other_users_job_is_empty(
        self, repo, other_user_id, job_a
    ):
        assert repo.get_status_history(other_user_id, job_a) == []


class TestResumeRepository:
    def test_add_resume_returns_id(self, connection, user_id):
        repo = ResumeRepository(connection)

        resume_id = repo.add_resume(
            user_id, "fake_resume.pdf", create_fake_resume(), "resume text"
        )

        assert isinstance(resume_id, int)

    def test_add_resume_unknown_user_raises(self, connection):
        repo = ResumeRepository(connection)

        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            repo.add_resume(67, "fake_resume.pdf", create_fake_resume(), "text")

    def test_get_resumes(self, connection, user_id):
        repo = ResumeRepository(connection)
        resume_id = repo.add_resume(
            user_id, "fake_resume.pdf", create_fake_resume(), "resume text"
        )

        rows = repo.get_resumes(user_id)

        assert len(rows) == 1
        row_id, file_name, uploaded_on = rows[0]
        assert row_id == resume_id
        assert file_name == "fake_resume.pdf"
        assert isinstance(uploaded_on, datetime)

    def test_get_resumes_only_returns_own_resumes(
        self, connection, user_id, other_user_id
    ):
        repo = ResumeRepository(connection)
        repo.add_resume(user_id, "fake_resume.pdf", create_fake_resume(), "text")

        assert repo.get_resumes(other_user_id) == []

    def test_get_resume_by_id(self, connection, user_id):
        repo = ResumeRepository(connection)
        resume_id = repo.add_resume(
            user_id, "fake_resume.pdf", create_fake_resume(), "text"
        )

        row_id, file_name, _ = repo.get_resume_by_id(user_id, resume_id)

        assert row_id == resume_id
        assert file_name == "fake_resume.pdf"

    def test_get_resume_by_id_unknown_id_raises(self, connection, user_id):
        repo = ResumeRepository(connection)

        with pytest.raises(FileNotFoundError):
            repo.get_resume_by_id(user_id, 67)

    def test_get_resume_by_id_other_users_resume_raises(
        self, connection, user_id, other_user_id
    ):
        repo = ResumeRepository(connection)
        resume_id = repo.add_resume(
            user_id, "fake_resume.pdf", create_fake_resume(), "text"
        )

        with pytest.raises(FileNotFoundError):
            repo.get_resume_by_id(other_user_id, resume_id)

    def test_get_resume_content_returns_stored_bytes(self, connection, user_id):
        repo = ResumeRepository(connection)
        content = create_fake_resume()
        resume_id = repo.add_resume(user_id, "fake_resume.pdf", content, "text")

        assert repo.get_resume_content(user_id, resume_id) == content

    def test_get_resume_content_unknown_id_raises(self, connection, user_id):
        repo = ResumeRepository(connection)

        with pytest.raises(FileNotFoundError):
            repo.get_resume_content(user_id, 67)

    def test_delete_resume(self, connection, user_id):
        repo = ResumeRepository(connection)
        resume_id = repo.add_resume(
            user_id, "fake_resume.pdf", create_fake_resume(), "text"
        )

        assert repo.delete_resume(user_id, resume_id) is True
        assert repo.get_resumes(user_id) == []

    def test_delete_resume_unknown_id_returns_false(self, connection, user_id):
        repo = ResumeRepository(connection)

        assert repo.delete_resume(user_id, 67) is False

    def test_delete_resume_other_users_resume_returns_false(
        self, connection, user_id, other_user_id
    ):
        repo = ResumeRepository(connection)
        resume_id = repo.add_resume(
            user_id, "fake_resume.pdf", create_fake_resume(), "text"
        )

        assert repo.delete_resume(other_user_id, resume_id) is False
        assert len(repo.get_resumes(user_id)) == 1


class TestAuthRepository:
    """SQL only: a real AuthRepository on the test database, no AuthService.

    Needs: AuthRepository, psycopg.errors.UniqueViolation, and the `connection`,
    `user_id` and `other_user_id` fixtures. Pass hash strings straight to the
    repository (e.g. "hash_a"): it doesn't care how they were made.
    """

    def test_add_user_creates_user_and_key(self, connection):
        # add_user returns (user_id, created_on). Afterwards,
        # get_user_by_api_key(<the key hash you passed>) returns that user_id.
        auth_repo = AuthRepository(connection)
        user_id, created_on = auth_repo.add_user("akliamrous", "password123", "hash_a")
        assert user_id == 1
        assert isinstance(created_on, datetime)

        ret_user = auth_repo.get_user_by_api_key("hash_a")
        assert ret_user is not None and ret_user == user_id

    def test_add_user_duplicate_username_raises(self, connection):
        # Same username twice -> psycopg.errors.UniqueViolation (the migration
        # makes username UNIQUE). Also: no second key row was left behind.
        auth_repo = AuthRepository(connection)

        user_id, created_on = auth_repo.add_user("akliamrous", "password123", "hash_a")
        assert user_id == 1
        assert isinstance(created_on, datetime)
        auth_repo.revoke_api_keys(1)
        with pytest.raises(psycopg.errors.UniqueViolation):
            auth_repo.add_user("akliamrous", "password1234", "hash_b")
        assert auth_repo.revoke_api_keys(1) is None

    def test_get_user_by_api_key_unknown_returns_none(self, connection):
        auth_repo = AuthRepository(connection)
        user_id, created_on = auth_repo.add_user("akliamrous", "password123", "hash_a")
        assert user_id == 1
        assert isinstance(created_on, datetime)

        res = auth_repo.get_user_by_api_key("hash_idk_lol")
        assert res is None

    def test_revoked_key_no_longer_resolves(self, connection, user_id):
        # insert_api_key_for_user_id, revoke_api_keys(user_id) ->
        # get_user_by_api_key returns None.
        auth_repo = AuthRepository(connection)
        auth_repo.insert_api_key_for_user_id("hash_a", user_id)

        auth_repo.revoke_api_keys(user_id)

        assert auth_repo.get_user_by_api_key("hash_a") is None

    def test_revoke_only_touches_that_users_keys(
        self, connection, user_id, other_user_id
    ):
        # Both users have a key. Revoke user_id's keys -> other_user_id's key
        # still resolves.
        auth_repo = AuthRepository(connection)
        auth_repo.insert_api_key_for_user_id("hash_a", user_id)
        auth_repo.insert_api_key_for_user_id("hash_b", other_user_id)

        auth_repo.revoke_api_keys(user_id)

        assert auth_repo.get_user_by_api_key("hash_b") is not None
        assert auth_repo.get_user_by_api_key("hash_a") is None

    def test_rotate_keys_replaces_old_key(self, connection, user_id):
        # `user_id` fixture creates the user "test_user". Give them an active key
        # "hash_old", then rotate_keys("test_user", "hash_new").
        # -> returns a datetime (created_on)
        # -> get_user_by_api_key("hash_old") is None
        # -> get_user_by_api_key("hash_new") == user_id
        auth_repo = AuthRepository(connection)
        auth_repo.insert_api_key_for_user_id("hash_old", user_id)

        created_on = auth_repo.rotate_keys("test_user", "hash_new")

        assert isinstance(created_on, datetime)

        assert auth_repo.get_user_by_api_key("hash_old") is None
        assert auth_repo.get_user_by_api_key("hash_new") == user_id

    def test_rotate_keys_unknown_user_returns_none(self, connection):
        # rotate_keys("nobody", "hash_new") -> None, and "hash_new" doesn't resolve.
        auth_repo = AuthRepository(connection)
        created_on = auth_repo.rotate_keys("nobody", "hash_new")

        assert created_on is None
        assert auth_repo.get_user_by_api_key("hash_new") is None

    def test_rotate_keys_user_with_no_active_key(self, connection, user_id):
        # The recovery case: the user exists but every key is revoked
        # (insert one, revoke_api_keys(user_id)). rotate_keys must still give
        # them a new key: "hash_new" resolves to user_id afterwards.
        # Read rotate_keys closely before you run this. What does it do when
        # the revoke step finds nothing?
        auth_repo = AuthRepository(connection)
        auth_repo.insert_api_key_for_user_id("hash_a", user_id)
        auth_repo.revoke_api_keys(user_id)

        created_on = auth_repo.rotate_keys("test_user", "hash_new")

        assert isinstance(created_on, datetime)

        assert auth_repo.get_user_by_api_key("hash_new") == user_id

    def test_rotate_keys_leaves_other_users_alone(
        self, connection, user_id, other_user_id
    ):
        # Both users have a key. Rotate "test_user" -> other_user's key still resolves.
        auth_repo = AuthRepository(connection)
        auth_repo.insert_api_key_for_user_id("hash_a", user_id)
        auth_repo.insert_api_key_for_user_id("hash_b", other_user_id)

        created_on = auth_repo.rotate_keys("test_user", "hash_new")

        assert isinstance(created_on, datetime)

        assert auth_repo.get_user_by_api_key("hash_a") is None
        assert auth_repo.get_user_by_api_key("hash_new") == user_id

        assert auth_repo.get_user_by_api_key("hash_b") == other_user_id
