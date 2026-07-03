import logging
import traceback

from fastapi import APIRouter, status
from sqlalchemy.exc import OperationalError
from sqlalchemy.sql import text
from infrastructure.postgress_driver.src.database import DatabaseSession
from app.customer_care_agent_pipeline.connectors import llm, embeddings, search_client
from config.config import settings

router = APIRouter()


def check_db_connection() -> tuple[bool, str]:
    try:
        with DatabaseSession() as session:
            result = session.execute(text("SELECT 1 AS result")).fetchone()

            if result and result[0] == 1:
                return True, "connected"

            return False, "not connected"
    except OperationalError:
        return False, "not connected"
    except Exception as e:
        logging.error(f"Error processing check_db_connection: {e}")
        logging.debug(
            f"Error processing check_db_connection: {e}\n{traceback.format_exc()}"
        )
        return False, f"Got error: {str(e)}"


def check_gigachat_connection() -> tuple[bool, str]:
    try:
        answer = llm.invoke("Hello")
        if answer:
            return True, "connected"
        else:
            return False, "no answer"
    except Exception as e:
        logging.error(f"Error processing check_gigachat_connection: {e}")
        logging.debug(
            f"Error processing check_gigachat_connection: {e}\n{traceback.format_exc()}"
        )
        return False, f"Got error: {str(e)}"


def check_embeddings_connection() -> tuple[bool, str]:
    try:
        answer = embeddings.embed_query("Hello")
        if answer:
            return True, "connected"
        else:
            return False, "no answer"
    except Exception as e:
        logging.error(f"Error processing check_embeddings_connection: {e}")
        logging.debug(
            f"Error processing check_embeddings_connection: {e}\n{traceback.format_exc()}"
        )
        return False, f"Got error: {str(e)}"


def check_opensearch_connection() -> tuple[bool, str]:
    try:
        indexes = search_client.indices.get_alias()
        index_names = list(indexes.keys())
        if not index_names:
            return False, "no indexes"

        return True, "connected"

    except Exception as e:
        logging.error(f"Error processing check_opensearch_connection: {e}")
        logging.debug(
            f"Error processing check_opensearch_connection: {e}\n{traceback.format_exc()}"
        )
        return False, f"Got error: {str(e)}"


def test_indices() -> str:
    try:
        indexes = search_client.indices.get_alias()
        index_names = list(indexes.keys())
        if not index_names:
            return "no indexes"
        if not settings["DOCUMENT_IDX_NAME"] in index_names:
            return f"no {settings['DOCUMENT_IDX_NAME']} in indexes"
        if not settings["SEGMENTS_IDX_NAME"] in index_names:
            return f"no {settings['SEGMENTS_IDX_NAME']} in indexes"

        check_req = {
            "size": 1,
            "_source": ["id"],
            "query": {"match_all": {}},
        }

        reqs = [
            {"index": settings["DOCUMENT_IDX_NAME"]},
            check_req,
            {"index": settings["SEGMENTS_IDX_NAME"]},
            check_req,
        ]

        search_res = search_client.msearch(body=reqs)

        if len(search_res["responses"]) != 2:
            return f"Got {len(search_res['responses'])} responses for two in indexes"

        for ind in search_res["responses"]:
            if not ind["hits"]["hits"]:
                return f"No items in index {ind['hits']['_index']}"

        return "correct"

    except Exception as e:
        logging.error(f"Error processing check_opensearch_connection: {e}")
        logging.debug(
            f"Error processing check_opensearch_connection: {e}\n{traceback.format_exc()}"
        )
        return f"Got error: {str(e)}"


@router.get(
    path="/heart_bit",
    status_code=status.HTTP_200_OK,
    name="Проверка работоспособности",
    description="Проверка жизнеспособности сервера.",
)
def heartbit() -> bool:
    return True


@router.get(
    path="/health",
    status_code=status.HTTP_200_OK,
    name="Проверка работоспособности",
    description='Проверка работоспособности сервера и инфраструктуры. Получаем "status": "healthy" если установлено соединение со всеми необходимыми подсистемами и получены корректные ответы',
)
def health_check() -> dict:
    try:
        db_ok, db_mess = check_db_connection()
        giga_ok, giga_mess = check_gigachat_connection()
        opensearch_ok, opensearch_mess = check_opensearch_connection()
        embeddings_ok, embeddings_mess = check_embeddings_connection()

        status = {
            "database": db_mess,
            "gigachat": giga_mess,
            "opensearch": opensearch_mess,
            "embeddings": embeddings_mess,
        }

        if db_ok and giga_ok and opensearch_ok and embeddings_ok:
            status["status"] = "healthy"
        else:
            status["status"] = "unhealthy"

        return status

    except Exception as e:
        logging.error(f"Error processing health check: {e}")
        logging.debug(f"Error processing health check: {e}\n{traceback.format_exc()}")
        return {"status": "unhealthy", "error": str(e)}


@router.get(
    path="/test_indices",
    status_code=status.HTTP_200_OK,
    name="Проверка работоспособности",
    description="Проверка жизнеспособности сервера.",
)
def heartbit() -> str:
    try:
        return test_indices()
    except Exception as e:
        logging.error(f"Error processing test indices: {e}")
        logging.debug(f"Error processing test indices: {e}\n{traceback.format_exc()}")
        return f"Got error: {str(e)}"
