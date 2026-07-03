import json
import traceback
from typing import Optional

import anyio
from aiokafka.errors import KafkaError
from faststream import FastStream
from sqlalchemy.exc import SQLAlchemyError

from app.schema.message import InputMessage, OutputMessage, OutputMessageSource
from app.schema.reaction import InputReaction
from app.server.kafka_broker import kafka_broker
from config.config import settings
from tools.base_exception import (
    BaseError,
    BadRequest,
    BaseHTTPException,
)
from tools.db_logging import (
    save_in_message,
    save_out_message,
    save_reaction,
    save_error,
)
from tools.logger import apply_file_config, get_root_logger
from tools.pipelines_processor import process_query
from tools.tasks import save_task

apply_file_config()
logging = get_root_logger()

kafka_broker.logger = logging

app = FastStream(kafka_broker, logger=logging)


def check_message_params(message: InputMessage) -> None:
    if not message.chat_id:
        raise BadRequest(detail="chat_id is required")
    elif not message.message_id:
        raise BadRequest(detail="message_id is required")
    elif not message.content:
        raise BadRequest(detail="content is required")


@kafka_broker.subscriber(settings["KAFKA_INPUT_TOPIC_MESSAGE"])
def process_message(message: InputMessage) -> Optional[OutputMessage]:
    try:
        logging.info("Got chat request")
        check_message_params(message)
        save_in_message(message)
        task = save_task(message,{})

        logging.info("Start pipeline")

        question = message.get_query()

        response = process_query(question, message.documents, task.id, user_id=message.user_id)
        logging.info("Got answer")

        out_sources = [OutputMessageSource(text=st) for st in response["sources"]]
        if response["answer"] is not None:
            out_mess = OutputMessage(
                user_id=message.user_id,
                chat_id=message.chat_id,
                message_id=message.message_id,
                content=response["answer"],
                enquiry_id=message.enquiry_id,
                sources=out_sources,
                error=None,
            )
            save_out_message(out_mess)

            anyio.from_thread.run(send_answer, out_mess)

    except Exception as e:
        logging.error(f"Got chat error {e} \n{traceback.format_exc()}")

        try:
            error_info = {"error": str(e), "traceback": traceback.format_exc()}

            save_error(
                error_info, chat_id=message.chat_id, message_id=message.message_id
            )

        except Exception as exc:
            logging.warning(
                f"Error writing error message log: {str(exc)} \n{traceback.format_exc()}"
            )

        if isinstance(e, BaseError) or isinstance(e, BaseHTTPException):
            out_mess = OutputMessage(
                user_id=message.user_id,
                chat_id=message.chat_id,
                message_id=message.message_id,
                enquiry_id=message.enquiry_id,
                content="",
                extended_content=None,
                sources=[],
                error=e.user_message,
            )
        else:
            out_mess = OutputMessage(
                user_id=message.user_id,
                chat_id=message.chat_id,
                message_id=message.message_id,
                enquiry_id=message.enquiry_id,
                content="",
                extended_content=None,
                sources=[],
                error=str(e),
            )

        anyio.from_thread.run(send_answer, out_mess)


@kafka_broker.subscriber(settings["KAFKA_INPUT_TOPIC_REACTION"])
def process_reaction(reaction: InputReaction) -> None:
    try:
        logging.info("Got reaction")
        save_reaction(reaction)
        logging.info("Reaction update")

    except Exception as e:
        logging.error(f"Got reacton error {e}")

        try:
            error_info = {"error": str(e), "traceback": traceback.format_exc()}
            save_error(
                error_info, chat_id=reaction.chat_id, message_id=reaction.message_id
            )

        except Exception as exc:
            logging.warning(
                f"Error writing error reaction log: {str(exc)} \n{traceback.format_exc()}"
            )


async def send_answer(mess: OutputMessage):
    try:
        save_out_message(mess)
        return await kafka_broker.publish(
            json.dumps(mess.model_dump(mode="json")),
            settings["KAFKA_OUTPUT_TOPIC_MESSAGE"],
        )

    except (SQLAlchemyError, KafkaError) as err:
        logging.error(
            f"Error during saving message to DB or sending to Kafka: {err} \n{traceback.format_exc()}"
        )
    except TypeError as err:
        logging.error(
            f"Error serializing message to JSON: {err} \n{traceback.format_exc()}"
        )
    except Exception as err:
        logging.error(
            f"An unexpected error occurred in send function: {err} \n{traceback.format_exc()}"
        )
