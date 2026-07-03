import traceback
from typing import Any
from tools.logger import LOGGER as logging

from app.customer_care_agent_pipeline.connectors import search_client
from config.config import settings
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    RetryError,
)
from opensearchpy.exceptions import TransportError

import threading

search_semaphore = threading.Semaphore(value=settings.get("MAX_PARALLEL_SEARCHES", 1))


@retry(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=4, max=10),
    retry=retry_if_exception_type(TransportError),
)
def search_with_retry(**kwargs: dict[str, Any]) -> dict[str, Any]:
    return search_client.msearch(**kwargs)


def parse_response(res: dict[str, Any]) -> list[dict[str, Any]]:
    response: list[dict[str, Any]] = []

    # Проверяем наличие ошибки в ответе OpenSearch
    if "error" in res:
        logging.error(f"OpenSearch error in response: {res['error']}")
        return response  # Возвращаем пустой список

    # Проверяем наличие hits
    if "hits" not in res or "hits" not in res.get("hits", {}):
        logging.warning(f"No hits in response: {res}")
        return response  # Возвращаем пустой список

    for hit in res["hits"]["hits"]:
        response.append(hit)

    # преобразуем обратно в список
    return response


def search(**kwargs: Any) -> list[list[dict[str, Any]]]:
    try:
        with search_semaphore:
            logging.debug(f"Sending search request with kwargs {kwargs}")
            response = search_with_retry(**kwargs)
            logging.debug(f"Got search response: {response}")
            data = [parse_response(r) for r in response["responses"]]

            return data
    except TransportError:
        logging.error(
            f"Transport error in search,  traceback: {traceback.format_exc()}"
        )
        raise Exception(
            "Извините, сейчас Opensearch недоступен. Повторите позднее."
        )
    except RetryError as e:
        logging.error(
            f"Transport error in search,  traceback: {traceback.format_exc()}"
        )
        if isinstance(e.last_attempt.exception(), TransportError):
            raise Exception(
                "Извините, сейчас Opensearch недоступен. Повторите позднее."
            )
        else:
            raise e.last_attempt.exception()


def get_documents(
    doc_ids: list[str],
    return_fields: list[str] = [
        "src",
        "content",
        "doc_name",
        "summary",
        "doc_id",
        "segment_name",
    ],
    idx_name: str | None = None,
):
    idx = idx_name or settings["DOCUMENT_IDX_NAME"]
    full_query = []
    for doc_id in doc_ids:
        query = {
            "_source": return_fields,
            "query": {
                "match": {
                    "doc_id": doc_id,
                }
            },
        }
        full_query.extend([{"index": idx}, query])

    response = search(
        body=full_query,
        index=idx,
    )
    answer = []
    for r in response:
        answer.append(r[0]["_source"])
    return answer


def text_search(
        search_queries: list[str],
        idx_name: str,
        search_fields: list[str],
        top_n: int = 30,
        return_fields: list[str] = [
            "text",
            "doc_name",
            "summary",
            "doc_id",
            "segment_name"
        ],
) -> list[dict[str, Any]]:
    search_bodies = []

    for q in search_queries:
        combined_query = {
            "bool": {
                "should": [
                    # cамый высокий приоритет: поиск по точной фразе
                    {
                        "match_phrase": {
                            search_fields[0]: {
                                "query": q,
                                "boost": 5.0
                            }
                        }
                    },
                    # высокий приоритет: все слова есть в документе
                    {
                        "multi_match": {
                            "query": q,
                            "operator": "AND",
                            "fields": search_fields,
                            "type": "cross_fields",
                            "boost": 4.0
                        }
                    },
                    # средний приоритет: поиск по префиксу
                    {
                        "dis_max": {
                            "queries": [
                                {"match_phrase_prefix": {field: q}} for field in search_fields
                            ],
                            "boost": 3.0
                        }
                    },
                    # базовый приоритет: поиск по любому слову (стандартный BM25)
                    {
                        "multi_match": {
                            "query": q,
                            "operator": "OR",
                            "fields": search_fields,
                            "type": "cross_fields",
                            "tie_breaker": 1.0,
                            "boost": 2.0
                        }
                    },
                ]
            }
        }
        body = {
            "size": top_n,
            "_source": return_fields,
            "query": combined_query,
        }
        search_bodies.extend([{"index": idx_name}, body])

    responses = search(index=idx_name, body=search_bodies)
    answer = []
    for response in responses:
        answer.append([r["_source"] for r in response])
    return answer


def vector_search(
    vectors: list[list[float]],
    idx_name: str,
    search_fields: list[str],
    size: int = 15,
    return_fields: list[str] = [
        "text",
        "doc_name",
        "summary",
        "doc_id",
        "segment_name",
    ],
) -> list:
    search_bodies = []
    for vector in vectors:
        for search_field in search_fields:
            body = {
                "_source": return_fields,
                "size": size,
                "query": {
                    "knn": {
                        search_field: {
                            "vector": vector,
                            "k": size,
                        }
                    }
                },
            }
            search_bodies.extend([{"index": idx_name}, body])
    responses = search(index=idx_name, body=search_bodies)
    answer = []
    for response in responses:
        answer.append([r["_source"] for r in response])
    return answer


def _match_query(
    search_queries: list[str],
    idx_name: str,
    search_fields: list[str],
    size: int = 10,
    return_fields: list[str] = [
        "text",
        "doc_name",
        "summary",
        "doc_id",
        "segment_name",
    ],
) -> list[dict[str, Any]]:
    search_bodies = []
    for q in search_queries:
        for search_field in search_fields:
            body = {
                "size": size,
                "_source": return_fields,
                "query": {"match": {search_field: q}},
            }
            search_bodies.extend([{"index": idx_name}, body])
    return search_bodies


def match_query(
    search_queries: list[str],
    idx_name: str,
    search_fields: list[str],
    size: int = 10,
    return_fields: list[str] = [
        "text",
        "doc_name",
        "summary",
        "doc_id",
        "segment_name",
    ],
) -> list[dict[str, Any]]:
    """Простой текстовый поиск

    :param search_query:
    :param idx_name:
    :param search_field:
    :param size:
    :param return_fields:
    :return:
    """
    full_search_bodies = _match_query(
        search_queries, idx_name, search_fields, size, return_fields
    )
    responses = search(index=idx_name, body=full_search_bodies)
    answer = []
    for response in responses:
        answer.append([r["_source"] for r in response])
    return answer


def _vector_match_query(
    vectors: list[list[float]],
    idx_name: str,
    search_fields: list[str],
    size: int = 5,
    return_fields: list[str] = [
        "text",
        "doc_name",
        "summary",
        "doc_id",
        "segment_name",
    ],
) -> dict[str, Any]:
    search_bodies = []
    for vector in vectors:
        for search_field in search_fields:
            body = {
                "_source": return_fields,
                "size": size,
                "query": {
                    "knn": {
                        search_field: {
                            "vector": vector,
                            "k": size,
                        }
                    }
                },
            }
            search_bodies.extend([{"index": idx_name}, body])

    return search_bodies


def multi_search(
    search_queries: list[str],
    vectors: list[list[float]],
    idx_name: str,
    size: int = 5,
    return_fields: list[str] = ["block", "powers", "text"],
) -> list[dict[str, Any]]:
    search_bodies = []
    search_bodies.extend(
        _match_query(
            search_queries,
            idx_name,
            search_fields=["powers"],
            size=size,
            return_fields=return_fields,
        )
    )
    search_bodies.extend(
        _vector_match_query(
            vectors,
            idx_name,
            search_fields=["vector_powers"],
            size=size,
            return_fields=return_fields,
        )
    )
    responses = search(index=idx_name, body=search_bodies)
    answer = []
    for response in responses:
        answer.append([r["_source"] for r in response])
    return answer
