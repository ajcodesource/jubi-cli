import io

from psycopg import Error as PostgresError
from pypdf import PdfReader

from jubi.api.core.models.Resume import Resume
from jubi.api.core.repository.resume_repository import ResumeRepository
from jubi.exceptions.exceptions import (
    ResumeAccessError,
    ResumeNotFoundError,
    ResumeUploadError,
)
from jubi.integrations.gemini.llm_client import LLM_Client


class ResumeService:
    def __init__(self, resume_repository: ResumeRepository, llm_client: LLM_Client):
        self.repo = resume_repository
        self.llm = llm_client

    def upload_resume(
        self, user_id: int, file_name: str, file_content: bytes, file_text: str
    ):

        try:
            self.repo.add_resume(user_id, file_name, file_content, file_text)
        except PostgresError as e:
            raise ResumeUploadError(f"Failed to upload {e}")

    def get_resumes(self, user_id: int) -> list[Resume]:
        try:
            rows = self.repo.get_resumes(user_id)
            res = [
                Resume(resume_id=resume[0], file_name=resume[1], upload_date=resume[2])
                for resume in rows
            ]
            return res
        except PostgresError as e:
            raise ResumeAccessError(f"Failed to get resumes {e}")
        except FileNotFoundError as e:
            raise ResumeAccessError(f"Failed to get resumes {e}")

    def get_most_recent_resume(self, user_id: int) -> Resume:
        try:
            res = self.repo.get_most_recent_resume(user_id)
            resume = Resume(resume_id=res[0], file_name=res[1], upload_date=res[2])
            return resume
        except PostgresError as e:
            raise ResumeAccessError(f"Failed to get resumes {e}")
        except FileNotFoundError as e:
            raise ResumeAccessError(f"Failed to get resumes {e}")

    def get_resume_by_id(self, user_id: int, resume_id: int) -> Resume:
        try:
            resume = self.repo.get_resume_by_id(user_id, resume_id)
            res = Resume(
                resume_id=resume[0], file_name=resume[1], upload_date=resume[2]
            )
            return res
        except PostgresError as e:
            raise ResumeAccessError(f"Failed to get resumes {e}")
        except FileNotFoundError as e:
            raise ResumeAccessError(
                f"Failed to get resume. Resume #{resume_id} doesn't exist {e}"
            )

    def delete_resume(self, user_id: int, resume_id: int) -> bool:
        try:
            success = self.repo.delete_resume(user_id, resume_id)
            return success
        except PostgresError as e:
            raise ResumeAccessError(f"Failed to delete resume {e}")

    def get_resume_content(self, user_id: int, resume_id: int) -> bytes:
        try:
            content = self.repo.get_resume_content(user_id, resume_id)
            return content
        except PostgresError as e:
            raise ResumeAccessError(f"Failed to delete resume {e}")
        except FileNotFoundError as e:
            raise ResumeNotFoundError(f"Failed to get resume {e}")

    def analyze_resume(self, user_id: int, resume_id: int, job_desc: str):
        resume_content = self.get_resume_content(user_id, resume_id)
        reader = PdfReader(io.BytesIO(resume_content))

        resume_text: str = ""
        for page in reader.pages:
            resume_text += page.extract_text()

        response = self.llm.send_prompt(resume_text, job_desc)

        return response
