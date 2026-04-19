from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional


class UserBase(BaseModel):
    username: str = Field(max_length=50)


class UserCreate(UserBase):
    pass


class UserResponse(UserBase):
    id: int
    is_admin: bool
    force_password_change: bool
    created_at: datetime

    class Config:
        from_attributes = True


class UserCreate(UserBase):
    password: str = Field(min_length=8)


class UserAdminResponse(UserBase):
    id: int
    is_admin: bool
    force_password_change: bool
    created_at: datetime

    class Config:
        from_attributes = True


class SubjectBase(BaseModel):
    name: str = Field(max_length=100)


class SubjectCreate(SubjectBase):
    pass


class SubjectResponse(SubjectBase):
    id: int
    user_id: int
    created_at: datetime

    class Config:
        from_attributes = True


class LessonBase(BaseModel):
    subject_id: int
    title: str = Field(max_length=200)
    content: str


class LessonCreate(LessonBase):
    pass


class LessonUpdate(LessonBase):
    pass


class LessonResponse(LessonBase):
    id: int
    user_id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ReviewSessionCreate(BaseModel):
    question_count: int = Field(default=5, ge=1, le=20)


class ReviewSessionResponse(BaseModel):
    id: int
    user_id: int
    lesson_id: int
    status: str
    question_count: int
    created_at: datetime
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class QuestionResponse(BaseModel):
    id: int
    session_id: int
    question_text: str
    correct_answer: str

    class Config:
        from_attributes = True


class AnswerSubmission(BaseModel):
    question_id: int
    user_answer: str


class AnswerResponse(BaseModel):
    id: int
    question_id: int
    user_answer: str
    is_correct: Optional[bool]
    llm_explanation: Optional[str]

    class Config:
        from_attributes = True


class GradingResult(BaseModel):
    question_id: int
    is_correct: bool
    explanation: str
