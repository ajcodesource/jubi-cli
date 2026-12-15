from datetime import datetime

import psycopg
import pytest
from fpdf import FPDF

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
    def test_status_history_unknown_id_returns_empty_array(self, connection):
        repo = JobRepository(connection)

        name, company, date_app, status = (
            "Software Engineer",
            "Microsoft",
            datetime(2026, 12, 1),
            "applied",
        )

        repo.add_job(name, company, date_app, status)

        assert repo.get_status_history(67) == []

    def test_status_history_rows_returned_oldest_first(self, connection):
        repo = JobRepository(connection)

        name, company, date_app, status = (
            "Software Engineer",
            "WSF Productions, LLC",
            datetime(2026, 12, 1),
            "applied",
        )

        repo.add_job(name, company, date_app, status)
        repo.update_job_status(1, "rejected", datetime(2026, 12, 2))
        status_history = repo.get_status_history(1)
        print(status_history)
        _, _, _, _, date_change_1 = status_history[0]
        _, _, _, _, date_change_2 = status_history[1]

        assert date_change_1 < date_change_2

    def test_status_history_add_job_adds_empty_prev(self, connection):
        repo = JobRepository(connection)

        name, company, date_app, status = (
            "Software Engineer - Robotics",
            "Eggman Empire, Inc.",
            datetime(2026, 12, 1),
            "applied",
        )
        repo.add_job(name, company, date_app, status)
        status_history_egg = repo.get_status_history(1)[0]
        _, egg_company, prev, _, _ = status_history_egg

        assert "Eggman Empire, Inc." == egg_company
        assert prev == ""

    def test_status_history_update_job_adds_correct_status(self, connection):
        repo = JobRepository(connection)

        name, company, date_app, status = (
            "Software Engineer - Robotics",
            "Eggman Empire, Inc.",
            datetime(2026, 12, 1),
            "applied",
        )
        repo.add_job(name, company, date_app, status)
        repo.update_job_status(1, "rejected", datetime(2026, 12, 2))
        status_history = repo.get_status_history(1)[1]
        _, egg_company, prev, new_stat, _ = status_history

        assert "Eggman Empire, Inc." == egg_company
        assert prev == "applied"
        assert new_stat == "rejected"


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
