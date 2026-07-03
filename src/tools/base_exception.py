from http import HTTPStatus
from typing import Any, Type, Optional

import pydantic
from fastapi import HTTPException
from pydantic import BaseModel, Field
from starlette import status


class BaseError(BaseModel):
    """Pydantic модель, описывающая BaseHTTPException json ответ"""

    user_message: str
    type: Optional[str] = Field("BaseError", description="Exception class name")
    detail: Optional[str] = None


class BaseHTTPException(HTTPException):
    """
    Базовый класс для создания исключений в системе, наследующий HTTPException.

    Attributes:
    http_code (int): HTTP статус-код ошибки (по умолчанию 400).
    detail (Any): Детали об ошибке, отправляемые в ответе (по умолчанию "Error occurred").
    user_message (str): Сообщение для пользователя (по умолчанию "Unexpected error").
    type (str): Имя класса исключения (по умолчанию "BaseHTTPException").

    Methods:
    response_model -> dict: Создает модель для корректного отображения исключений в API ответах.
    """

    http_code: int = 400
    detail: Any = "Error occurred"
    user_message: str = "Unexpected error"
    type: str = "BaseHTTPException"

    def __init__(
        self,
        detail: Any = None,
        user_message: Optional[str] = None,
        status_code: Optional[int] = None,
        exc_type: Optional[str] = None,
    ):
        self.user_message = user_message or self.user_message
        self.type = exc_type or self.__class__.__name__
        super().__init__(status_code=status_code or self.http_code, detail=detail or self.detail)

    @property
    def response_model(self) -> dict:
        """
        Создает pydantic модель для корректного отображения исключений в документации API.

        Returns:
        dict: Описание исключения для OpenAPI спецификации.
        """
        model = pydantic.create_model(
            f"{self.__class__.__name__}",
            detail=(str, self.detail),
            user_message=(str, self.user_message),
            type=(str, self.__class__.__name__),
        )

        response = {
            self.http_code: {
                "description": HTTPStatus(self.http_code).phrase,
                "model": BaseError,
                "content": {
                    "application/json": {
                        "examples": {
                            model.__name__: {
                                "summary": model.__name__,
                                "value": model().model_dump(mode="json"),
                            }
                        }
                    }
                },
            }
        }
        return response


def get_exception_responses(*args: Type[BaseHTTPException | Any]) -> dict:
    """
    Функция для добавления классов BaseHTTPException в ответы API.

    Parameters:
    *args (Type[BaseHTTPException]): Произвольное количество классов исключений для добавления в OpenAPI.

    Returns:
    dict: Словарь с HTTP кодами и описанием ошибок для документации OpenAPI.
    """
    responses: dict = dict()
    for cls in args:
        response = cls().response_model
        http_code = next(iter(response))
        if http_code in responses:
            responses[http_code]["content"]["application/json"]["examples"].update(
                response[http_code]["content"]["application/json"]["examples"]
            )
        else:
            responses.update(response)
    return responses


class ServerException(BaseHTTPException):
    """Класс исключения для ошибок сервера"""

    http_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    detail = "Internal server error"
    user_message = "Ошибка сервера"


class UniqueViolation(BaseHTTPException):
    """Класс исключения для ошибок уникальности"""

    http_code = status.HTTP_409_CONFLICT
    detail = "Unique field violation"
    user_message = "Уникальное поле уже существует"


class NotFound(BaseHTTPException):
    """Класс исключения для ошибки 'Объект не найден'"""

    http_code = status.HTTP_404_NOT_FOUND
    detail = "Not Found"
    user_message = "Объект не найден"


class Forbidden(BaseHTTPException):
    """Класс исключения для ошибки 'Недостаточно прав'"""

    http_code = status.HTTP_403_FORBIDDEN
    detail = "Forbidden"
    user_message = "У вас не достаточно прав для этих действий"


class UnprocessableEntity(BaseHTTPException):
    """Класс исключения для ошибки 'Неправильные данные'"""

    http_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    detail = "Unprocessable Entity"
    user_message = "Неправильно введены данные"


class BadRequest(BaseHTTPException):
    """Класс исключения для ошибки 'Некорректный запрос'"""

    http_code = status.HTTP_400_BAD_REQUEST
    detail = "Bad Request"
    user_message = "Bad request"


class TooManyRequests(BaseHTTPException):
    """Класс исключения для ошибки 'Большое количество запросов'"""

    http_code = status.HTTP_429_TOO_MANY_REQUESTS
    detail = "To Many Requests"
    user_message = "Сервер перегружен повторите попытку позже"


class Locked(BaseHTTPException):
    """Класс исключения для ошибки 'Большое количество запросов'"""

    http_code = status.HTTP_423_LOCKED
    detail = "Locked"
    user_message = "Заблокировано"
