# infrastructure/ecm/schemas.py
from typing import List, Optional

from pydantic import BaseModel, Field, constr


class ECMDocumentIn(BaseModel):
    """
    Описание документа, который нужно выгрузить из ECM.
    Это то, что пойдёт в body запроса к микросервису.
    """

    id: str = Field(
        ...,
        description="Идентификатор документа в ECM (UUID в фигурных скобках)",
    )
    with_sign: bool = Field(
        default=False,
        description="Параметр withSign по контракту ECM. Можно всегда передавать False.",
    )
    attributes: List[str] = Field(
        default_factory=list,
        description="Какие атрибуты документа вернуть в JSON-части ответа",
    )


class ECMRetrieveRequest(BaseModel):
    """
    Входная модель нашего клиента: какие документы хотим забрать.
    """

    documents: List[ECMDocumentIn]


class ECMDocumentMeta(BaseModel):
    """
    Метаданные по одному документу из JSON-части 'response' ECM.
    Берём только то, что нужно для связки с файлом.
    """

    id: str = Field(..., description="ID документа (как в запросе)")
    fileName: str = Field(
        ...,
        description="Уникальный идентификатор файла (filename в multipart-части с документом)",
    )
    contentType: Optional[str] = Field(
        None,
        description="MIME-тип документа",
    )

    model_config = {"extra": "ignore"}  # остальные поля из контракта нам не нужны


class ECMResponseMeta(BaseModel):
    """
    JSON-часть 'response' из ответа ECM.
    """

    documents: List[ECMDocumentMeta] = Field(default_factory=list)


class ECMDownloadedFile(BaseModel):
    """
    ОДНА МОДЕЛЬ = ОДИН ФАЙЛ документа из multipart-ответа.
    Подписей в принципе не трогаем.
    """

    document_id: str = Field(..., description="ID документа в ECM (из JSON-метаданных)")
    file_name: str = Field(..., description="fileName из ECM (имя файла в multipart)")
    content: bytes = Field(..., description="Сырые байты файла")
    content_type: Optional[str] = Field(
        None,
        description="MIME-тип файла (из contentType в метаданных ECM)",
    )
