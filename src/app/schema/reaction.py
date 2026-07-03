from enum import StrEnum, auto
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class Reaction(StrEnum):
    good = auto()
    bad = auto()


class InputReaction(BaseModel):
    user_id: Optional[str] = Field(default=None, description="Логин пользователя, формирующего вопрос к ИИ-агенту, может быть null для первичного сообщения")
    chat_id: UUID = Field(..., description="Уникальный идентификатор чата в формате UUID4")
    message_id: UUID = Field(..., description="Уникальный идентификатор сообщения (вопроса пользователя) в формате UUID4")
    enquiry_id: str = Field(..., description="Идентификатор правового запроса")
    reaction_type: Optional[Reaction] = Field(..., description="Пользовательская оценка ответа: bad, good или null если оценку снял/не поставил")
