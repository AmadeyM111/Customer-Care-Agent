from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ClassificationType(str, Enum):
    GENERAL_LAW = "GENERAL_LAW"
    POWER_OF_ATTORNEY = "POWER_OF_ATTORNEY"
    OTHER = "OTHER"


class InputMessage(BaseModel):
    user_id: Optional[str] = Field(
        default=None,
        description="Логин пользователя, формирующего вопрос к ИИ-агенту, может быть null для первичного сообщения",
    )
    chat_id: UUID = Field(
        ..., description="Уникальный идентификатор чата в формате UUID4"
    )
    message_id: UUID = Field(
        ...,
        description="Уникальный идентификатор сообщения (вопроса пользователя) в формате UUID4",
    )
    content: str = Field(..., description="Текст вопроса от пользователя")
    comment: Optional[str] = Field(
        ..., description="Комментарий к вопросу от пользователя, если нету - поле null"
    )
    enquiry_id: str = Field(..., description="Идентификатор правового запроса")
    documents: Optional[list[str]] = Field(
        default=[],
        description="Список документов, которые пользователь хочет добавить к вопросу",
    )

    def get_query(self) -> str:
        if not self.comment:
            return self.content
        else:
            return self.content + "\n" + self.comment


class OutputMessageSource(BaseModel):
    text: str = Field(..., description="Текст источника")


class OutputMessage(BaseModel):
    user_id: Optional[str] = Field(
        default=None,
        description="Логин пользователя, формирующего вопрос к ИИ-агенту, может быть null для первичного сообщения",
    )
    chat_id: UUID = Field(
        ..., description="Уникальный идентификатор чата в формате UUID4"
    )
    message_id: UUID = Field(
        ...,
        description="Уникальный идентификатор сообщения (вопроса пользователя) в формате UUID4",
    )
    content: str = Field(..., description="Текст основного ответа от ИИ-агента (обоснование, заключение, цитата)")
    reasoning: Optional[str] = Field(
        default=None, description="Аналитическая часть ответа (рассуждение, анализ доверенности). Заполняется для ответов по доверенности."
    )
    error: Optional[str] = Field(
        default=None, description="Если нет ошибки, то null, если есть то ошибка"
    )
    enquiry_id: str = Field(..., description="Идентификатор правового запроса")
    sources: list[OutputMessageSource] = Field(..., description="Список источников")


class FakeOCR(BaseModel):
    page_number: str = Field(..., description="Номер страницы")
    query: str = Field(..., description="Запрос")
