from pydantic import BaseModel, Field


class User(BaseModel):
    username: str = Field(description="Username")
    password: str = Field(description="Password")
