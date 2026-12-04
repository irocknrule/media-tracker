"""Validated requests and responses for personal active recall studies."""
from datetime import date, datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class TopicInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    subject: str = Field(default='', max_length=100)
    source: str = Field(default='', max_length=2000)
    notes: str = Field(default='', max_length=50000)
    archived: bool = False
    initial_review_date: date = Field(ge=date(1900, 1, 1), le=date(2100, 12, 31))

    @field_validator('title', 'subject', 'source')
    @classmethod
    def trim_text(cls, value):
        value = value.strip()
        return value

    @field_validator('title')
    @classmethod
    def nonempty_title(cls, value):
        if not value:
            raise ValueError('Enter a topic title')
        return value


class SessionInput(BaseModel):
    studied_on: date = Field(ge=date(1900, 1, 1), le=date(2100, 12, 31))
    duration_minutes: int = Field(ge=1, le=1440)
    result: Literal['again', 'hard', 'good', 'easy']
    interval_days: Optional[int] = Field(default=None, ge=1, le=3650)
    scheduling_mode: Optional[Literal['automatic', 'manual']] = None
    notes: str = Field(default='', max_length=50000)
    knowledge_gaps: str = Field(default='', max_length=50000)


    @model_validator(mode='after')
    def resolve_scheduling_mode(self):
        # Older clients send interval_days without a mode: preserve that override.
        if self.scheduling_mode is None:
            self.scheduling_mode = 'manual' if self.interval_days is not None else 'automatic'
        if self.scheduling_mode == 'manual' and self.interval_days is None:
            raise ValueError('A manual review interval is required')
        return self


class ReviewOption(BaseModel):
    interval_days: int
    next_review_date: date


class ReviewOptionsResponse(BaseModel):
    algorithm: str
    desired_retention: float
    studied_on: date
    previous_due_date: date
    elapsed_days: Optional[int]
    overdue_days: int
    options: dict[str, ReviewOption]


class SessionResponse(SessionInput):
    model_config = ConfigDict(from_attributes=True)
    interval_days: int
    scheduling_mode: Literal['automatic', 'manual']
    id: int
    topic_id: int
    created_at: datetime


class AttachmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    topic_id: int
    session_id: Optional[int]
    filename: str
    content_type: str
    size_bytes: int
    created_at: datetime


class TopicResponse(TopicInput):
    model_config = ConfigDict(from_attributes=True)
    id: int
    next_review_date: date
    last_studied_on: Optional[date]
    last_result: Optional[str]
    session_count: int
    total_minutes: int
    created_at: datetime


class TextAnswerInput(BaseModel):
    text: str = Field(min_length=1, max_length=50000)

    @field_validator('text')
    @classmethod
    def valid_text(cls, value):
        if not value.strip():
            raise ValueError('Enter an answer key before saving')
        try:
            value.encode('utf-8')
        except UnicodeEncodeError:
            raise ValueError('Use valid Unicode text')
        return value
