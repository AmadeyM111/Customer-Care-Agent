import math
import traceback
from datetime import UTC, datetime
from inspect import currentframe, getframeinfo
from typing import Any, Dict, Optional, Type, TypeVar, cast
from pydantic import BaseModel
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from infrastructure.postgress_driver.src.database import DatabaseSession
from tools.base_exception import NotFound
from tools.logger import LOGGER as logging


T = TypeVar("T", bound=BaseModel)


class BaseRepository:
    @staticmethod
    def _get_orm_model(model: Type[BaseModel]) -> Any:
        if hasattr(model, "model_config") and hasattr(model.model_config, "orm_model"):
            return model.model_config.orm_model
        if hasattr(model, "__config__") and hasattr(model.__config__, "orm_model"):
            return model.__config__.orm_model
        if hasattr(model, "Config") and hasattr(model.Config, "orm_model"):
            return model.Config.orm_model
        raise ValueError(f"Не удалось получить ORM модель из {model.__name__}")

    @staticmethod
    def _validate_filters(orm_model: Any, filters: Dict[str, Any]) -> None:
        """Проверяет, что все ключи в фильтрах существуют в модели."""
        if not filters:
            return

        columns = inspect(orm_model).columns.keys()
        invalid_keys = [key for key in filters if key not in columns]
        if invalid_keys:
            raise ValueError(f"Недопустимые ключи фильтрации: {invalid_keys}")

    @staticmethod
    def _validate_order_column(orm_model: Any, order_by: str) -> str:
        """Проверяет, что столбец для сортировки существует в модели."""
        if not order_by:
            return order_by

        order_column = order_by.lstrip("-")
        columns = inspect(orm_model).columns.keys()
        if order_column not in columns:
            logging.warning(ValueError(f"Недопустимый столбец для сортировки: {order_column}"))
            return
        return order_by

    @staticmethod
    def _log_exception(e: Exception, method_name: str, additional_info: Dict[str, Any] = None) -> None:
        """Расширенное логирование исключений с информацией о контексте."""
        # Получение текущего фрейма стека и имени вызывающего метода
        caller_frame = currentframe().f_back
        caller_info = getframeinfo(caller_frame)

        # Получаем данные о строке кода, где произошла ошибка
        error_line = caller_info.code_context[0].strip() if caller_info.code_context else "Неизвестная строка"
        error_line_number = caller_info.lineno

        # Формируем дополнительную информацию для включения в лог
        error_info = {
            "error_type": type(e).__name__,
            "error_message": str(e),
            "method": method_name,
            "file": caller_info.filename,
            "line_number": error_line_number,
            "line_code": error_line,
            "stack_trace": traceback.format_exc(),
        }

        # Добавляем дополнительную информацию, если она была предоставлена
        if additional_info:
            error_info.update(additional_info)

        # Логируем информацию в структурированном формате
        logging.error(
            f"Ошибка в методе {method_name} ({error_info['file']}:{error_info['line_number']}): {error_info['error_message']}",
            extra={"error_details": error_info},
        )

        raise e

    @staticmethod
    def create(data: T) -> T:
        """Создает новую запись в БД."""
        method_name = "create"
        model_class = cast(Type[T], type(data))

        try:
            orm_model = BaseRepository._get_orm_model(model_class)
            data_dict = data.model_dump(exclude_unset=True, mode="json")  # For UUID -> str

            if hasattr(orm_model, "created_at") and "created_at" not in data_dict:
                data_dict["created_at"] = datetime.now(tz=UTC)

            with DatabaseSession() as session:
                try:
                    db_instance = orm_model(**data_dict)
                    session.add(db_instance)
                    session.commit()
                    session.refresh(db_instance)
                    return model_class.model_validate(db_instance)
                except IntegrityError as e:
                    session.rollback()
                    BaseRepository._log_exception(
                        e,
                        method_name,
                        {
                            "error_type": "UniqueViolation",
                            "model": model_class.__name__,
                            "data": str(data_dict),
                        },
                    )
                    raise
                except SQLAlchemyError as e:
                    session.rollback()
                    BaseRepository._log_exception(e, method_name, {"model": model_class.__name__, "data": str(data_dict)})
                    raise
        except Exception as e:
            BaseRepository._log_exception(
                e, method_name, {"model": model_class.__name__ if "model_class" in locals() else "Unknown"}
            )
            raise

    @staticmethod
    def update(key: Dict[str, Any], data: T) -> T:
        """Обновляет запись в БД."""
        method_name = "update"
        model_class = cast(Type[T], type(data))

        try:
            orm_model = BaseRepository._get_orm_model(model_class)
            BaseRepository._validate_filters(orm_model, key)
            update_data = data.model_dump(exclude_unset=True)

            with DatabaseSession() as session:
                try:
                    stmt = select(orm_model).filter_by(**key)
                    result = session.execute(stmt).scalars().first()

                    if not result:
                        raise NotFound(f"Запись не найдена по ключу: {key}")

                    for field, value in update_data.items():
                        setattr(result, field, value)

                    session.commit()
                    session.refresh(result)
                    return model_class.model_validate(result)
                except SQLAlchemyError as e:
                    session.rollback()
                    BaseRepository._log_exception(
                        e, method_name, {"model": model_class.__name__, "key": str(key), "data": str(update_data)}
                    )
                    raise
        except Exception as e:
            BaseRepository._log_exception(
                e, method_name, {"model": model_class.__name__ if "model_class" in locals() else "Unknown", "key": str(key)}
            )
            raise

    @staticmethod
    def retrieve(
        key: Dict[str, Any],
        model: Type[T],
        raise_exception: bool = True,
        exception_details_text: Optional[str] = None,
        exception_user_message: Optional[str] = None,
    ) -> Optional[T]:
        """Получает запись по ключу."""
        method_name = "retrieve"

        try:
            orm_model = BaseRepository._get_orm_model(model)
            BaseRepository._validate_filters(orm_model, key)

            with DatabaseSession() as session:
                try:
                    stmt = select(orm_model).filter_by(**key)
                    result = session.execute(stmt).scalars().first()

                    if not result:
                        if raise_exception:
                            raise NotFound(
                                detail=exception_details_text or f"Record not found for key: {key}",
                                user_message=exception_user_message or "Объект не найден",
                            )
                        return None
                    return model.model_validate(result)
                except NotFound:
                    raise
                except SQLAlchemyError as e:
                    BaseRepository._log_exception(e, method_name, {"model": model.__name__, "key": str(key)})
                    raise
        except Exception as e:
            # Не логируем NotFound, так как это ожидаемое поведение
            if not isinstance(e, NotFound):
                BaseRepository._log_exception(
                    e, method_name, {"model": model.__name__ if "model" in locals() else "Unknown", "key": str(key)}
                )
            raise

    @staticmethod
    def bulk_retrieve(
        model: Type[T],
        key: Optional[Dict] = None,
        order_by: Optional[str] = "-created_at",
        page_size: Optional[int] = None,
        page: Optional[int] = None,
        filters: Optional[dict] = None,
        limit: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Получает список записей с пагинацией и фильтрацией."""
        method_name = "bulk_retrieve"

        try:
            orm_model = BaseRepository._get_orm_model(model)

            if key:
                BaseRepository._validate_filters(orm_model, key)
            if filters:
                BaseRepository._validate_filters(orm_model, filters)
            if order_by:
                order_by = BaseRepository._validate_order_column(orm_model, order_by)

            with DatabaseSession() as session:
                try:
                    query = select(orm_model)
                    if key:
                        query = query.filter_by(**key)

                    if order_by:
                        order_column = order_by.lstrip("-")
                        order_attr = getattr(orm_model, order_column)
                        query = query.order_by(order_attr.desc() if order_by.startswith("-") else order_attr)

                    if filters:
                        query = query.filter_by(**filters)
                    if limit:
                        query = query.limit(limit)
                    results = session.execute(query).scalars().all()
                    if not page_size:
                        return {"items": [model.model_validate(r) for r in results], "total": len(results), "page": 1, "pages": 1}

                    page = page or 1
                    page_size = page_size or 10
                    total_records = session.execute(select(func.count()).select_from(orm_model)).scalar()
                    total_pages = math.ceil(total_records / page_size)

                    query = query.offset((page - 1) * page_size).limit(page_size)

                    return {
                        "items": [model.model_validate(r) for r in results],
                        "total": total_records,
                        "page": page,
                        "pages": total_pages,
                    }
                except SQLAlchemyError as e:
                    BaseRepository._log_exception(
                        e,
                        method_name,
                        {
                            "model": model.__name__,
                            "filters": str(key),
                            "order_by": order_by,
                            "page": page,
                            "page_size": page_size,
                        },
                    )
                    raise
        except Exception as e:
            BaseRepository._log_exception(
                e,
                method_name,
                {"model": model.__name__ if "model" in locals() else "Unknown", "filters": str(key), "order_by": order_by},
            )
            raise

    @staticmethod
    def delete(key: Dict[str, Any], model: Type[T]) -> None:
        """Удаляет запись из БД."""
        method_name = "delete"

        try:
            orm_model = BaseRepository._get_orm_model(model)
            BaseRepository._validate_filters(orm_model, key)

            with DatabaseSession() as session:
                try:
                    stmt = select(orm_model).filter_by(**key)
                    result = session.execute(stmt).scalars().first()

                    if not result:
                        raise NotFound(f"Запись не найдена по ключу: {key}")

                    session.delete(result)
                    session.commit()
                except SQLAlchemyError as e:
                    session.rollback()
                    BaseRepository._log_exception(e, method_name, {"model": model.__name__, "key": str(key)})
                    raise
        except Exception as e:
            BaseRepository._log_exception(
                e, method_name, {"model": model.__name__ if "model" in locals() else "Unknown", "key": str(key)}
            )
            raise

    @staticmethod
    def bulk_delete(model: Type[T], filters: Optional[Dict] = None) -> None:
        """Массовое удаление записей."""
        method_name = "bulk_delete"

        try:
            orm_model = BaseRepository._get_orm_model(model)

            if not filters:
                raise ValueError("Необходимо передать `filters` для массового удаления.")

            BaseRepository._validate_filters(orm_model, filters)

            with DatabaseSession() as session:
                try:
                    stmt = select(orm_model).filter_by(**filters)
                    results = session.execute(stmt).scalars().all()

                    for result in results:
                        session.delete(result)

                    session.commit()
                except SQLAlchemyError as e:
                    session.rollback()
                    BaseRepository._log_exception(
                        e,
                        method_name,
                        {"model": model.__name__, "filters": str(filters), "count": len(results) if "results" in locals() else 0},
                    )
                    raise
        except Exception as e:
            BaseRepository._log_exception(
                e, method_name, {"model": model.__name__ if "model" in locals() else "Unknown", "filters": str(filters)}
            )
            raise
