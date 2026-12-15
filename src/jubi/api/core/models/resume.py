from datetime import datetime

from pydantic import BaseModel, Field


class Resume(BaseModel):
    resume_id: int = Field(description="Resume ID")
    file_name: str = Field(description="Resume file name")
    upload_date: datetime = Field(description="When file was uploaded")
