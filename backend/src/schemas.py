from pydantic import BaseModel, EmailStr, Field
from typing import Literal

class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=80)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: str

class AuthOut(BaseModel):
    token: str
    user: UserOut

class PredictionIn(BaseModel):
    innings: int = Field(ge=1)
    over: int = Field(ge=1)
    bucket: Literal["0-5", "6-10", "11+"]

class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)

class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)

class SimulateIn(BaseModel):
    count: int = Field(default=1, ge=1, le=12)
