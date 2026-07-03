from datetime import datetime
from enum import StrEnum, auto
from typing import Optional
from uuid import UUID

from pydantic import BaseModel

from app.schema.message import InputMessage
from infrastructure.postgress_driver.models.sql_alchemy_models import Log, Task


class LogType(StrEnum):
    request = auto()
    answer = auto()
    error = auto()
    reaction = auto()
    performance = auto()


class LogSchema(BaseModel):
    """Pydantic-модель для хранения связи между идентификатором запроса, пользователем и чатом."""

    id: Optional[UUID] = None
    type: Optional[LogType] = None
    data: Optional[dict] = None
    dt: Optional[datetime] = None
    message_id: Optional[UUID] = None
    chat_id: Optional[UUID] = None

    class Config:
        from_attributes = True
        orm_model = Log


class TaskSchema(BaseModel):
    id: Optional[UUID] = None
    in_message: Optional[InputMessage] = None
    chat_id: Optional[UUID] = None
    message_id: Optional[UUID] = None
    meta: Optional[dict] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True
        orm_model = Task
