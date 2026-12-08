from pathlib import Path
import psycopg
import pytest
from jubi.api.core.repository.resume_repository import ResumeRepository
from jubi.api.core.repository.job_repository import JobRepository
from fpdf import FPDF
from datetime import datetime


def create_fake_resume(dir):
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

    # Save the file

    pdf.output(dir)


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
        ] == ([True] * 5)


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
    def test_add_resume(self, tmp_path):
        # arrange
        dir = Path(tmp_path / "fake_desktop")
        dir.mkdir(parents=True, exist_ok=True)
        create_fake_resume(str(dir / "fake_resume.pdf"))

        repo = ResumeRepository(tmp_path / "resumes")

        repo.add_resume(dir / "fake_resume.pdf")

        assert Path(repo.resume_path / "fake_resume.pdf").exists()

    def test_add_resume_doesnt_exist(self, tmp_path):
        # arrange
        dir = Path(tmp_path / "fake_desktop")
        dir.mkdir(parents=True, exist_ok=True)
        create_fake_resume(str(dir / "fake_resume.pdf"))

        repo = ResumeRepository(tmp_path / "resumes")
        bad_resume = Path(tmp_path / "John_Amrous_Resume.pdf")

        with pytest.raises(OSError):
            repo.add_resume(bad_resume)

    def test_get_resumes(self, tmp_path):
        dir = Path(tmp_path / "fake_desktop")
        dir.mkdir(parents=True, exist_ok=True)
        create_fake_resume(str(dir / "fake_resume.pdf"))

        repo = ResumeRepository(tmp_path / "resumes")

        repo.add_resume(dir / "fake_resume.pdf")

        assert len(repo.get_resumes()) == 1
