import logging
import traceback
from typing import Optional
from uuid import UUID

from app.schema.db import LogSchema, LogType
from app.schema.message import InputMessage, OutputMessage
from app.schema.reaction import InputReaction
from tools.performance_analytics import PerformanceMetric
from infrastructure.postgress_driver.src import db_repository
from tools.tasks import get_mess_ids
from tools.logger import LOGGER as logging


def save_performance_metric(metric: PerformanceMetric) -> LogSchema:
    """Сохранение метрики производительности в логах"""
    log_metric = LogSchema(
        type=LogType.performance,
        data={
            "task_id": str(metric.task_id),
            "metric_type": metric.metric_type.value,
            "value": metric.value,
            "timestamp": metric.timestamp.isoformat(),
            "metadata": metric.metadata,
            "user_id": metric.user_id,
            "chat_id": str(metric.chat_id) if metric.chat_id else None,
            "query_text": metric.query_text
        },
        chat_id=metric.chat_id,
        message_id=None,  # Для метрик производительности message_id может быть None
    )
    saved_log_metric = db_repository.create(data=log_metric)
    return saved_log_metric


def save_in_message(message: InputMessage) -> LogSchema:
    log_request = LogSchema(
        type=LogType.request,
        data=message.model_dump(mode="json"),
        chat_id=message.chat_id,
        message_id=message.message_id,
    )
    saved_log_request = db_repository.create(data=log_request)
    return saved_log_request


def save_out_message(out_mess: OutputMessage) -> LogSchema:
    log_result = LogSchema(
        type=LogType.answer,
        data=out_mess.model_dump(mode="json"),
        chat_id=out_mess.chat_id,
        message_id=out_mess.message_id,
    )
    saved_log_result = db_repository.create(data=log_result)
    return saved_log_result


def save_reaction(reaction: InputReaction) -> LogSchema:
    log_reaction = LogSchema(
        type=LogType.reaction,
        data=reaction.model_dump(mode="json"),
        chat_id=reaction.chat_id,
        message_id=reaction.message_id,
    )
    saved_log_reaction = db_repository.create(data=log_reaction)
    return saved_log_reaction


def save_error(
        error_data: dict,
        chat_id: Optional[UUID] = None,
        message_id: Optional[UUID] = None,
        task_id: Optional[UUID] = None
):
    try:
        if chat_id and message_id:
            log_result = LogSchema(
                type=LogType.error,
                data=error_data,
                chat_id=chat_id,
                message_id=message_id,
            )
            db_repository.create(data=log_result)
        elif task_id:
            chat_id, message_id = get_mess_ids(task_id)
            log_result = LogSchema(
                type=LogType.error,
                data=error_data,
                chat_id=chat_id,
                message_id=message_id,
            )
            db_repository.create(data=log_result)

        else:
            logging.warning(f"No ids provided to save error")
    except Exception as exc:
        logging.error(f"Error saving error: {exc}\n{traceback.format_exc()}")