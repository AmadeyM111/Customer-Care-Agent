import logging
import time
import uuid
from uuid import UUID

from gigachat.exceptions import ResponseError
from langchain_core.callbacks import UsageMetadataCallbackHandler

from app.customer_care_agent_pipeline.graph_classify import graph
from app.customer_care_agent_pipeline.graph_ocr import graph_ocr_process as graph_ocr, graph_ocr_process
from app.utils.langfuse.client import get_langfuse_callback, langfuse_invoke_config
from app.customer_care_agent_pipeline.postprocessing import extract_sources
from config.config import settings

logger = logging.getLogger(__name__)


def _build_callbacks(task_id: UUID, user_id: str | None = None, tags: list[str] | None = None) -> tuple[list, UsageMetadataCallbackHandler]:
    usage_callback = UsageMetadataCallbackHandler()
    callbacks = [usage_callback]
    langfuse_callback = get_langfuse_callback(
        session_id=str(task_id),
        user_id=user_id,
        tags=tags or ["customer-care-agent", "pipeline"],
        metadata={"task_id": str(task_id)},
    )
    if langfuse_callback is not None:
        callbacks.append(langfuse_callback)
    return callbacks, usage_callback


def _extract_usage(usage_callback: UsageMetadataCallbackHandler) -> tuple[int, int]:
    if not usage_callback.usage_metadata:
        return 0, 0
    model = next(iter(usage_callback.usage_metadata))
    usage = usage_callback.usage_metadata.get(model, {})
    return usage.get("input_tokens", 0), usage.get("output_tokens", 0)


def _log_gigachat_error(e: ResponseError) -> None:
    # ResponseError(url, status_code, content, headers) — данные в args
    args = e.args if e.args else ()
    status = args[1] if len(args) > 1 else None
    content = args[2] if len(args) > 2 else b""
    headers = args[3] if len(args) > 3 else {}
    if isinstance(content, bytes):
        content = content.decode("utf-8", errors="replace")
    logger.error(
        "GigaChat API error: status=%s x-request-id=%s x-session-id=%s content=%s",
        status,
        headers.get("x-request-id", "N/A") if hasattr(headers, "get") else "N/A",
        headers.get("x-session-id", "N/A") if hasattr(headers, "get") else "N/A",
        content,
    )


def process_query(query, documents: list[str], task_id: UUID, user_id: str | None = None):
    inputs = {
        "messages": [("user", query)],
        "documents": documents,

        # For logging
        "task_id": task_id
    }

    callbacks, usage_callback = _build_callbacks(task_id, user_id=user_id, tags=["customer-care-agent", "pipeline", "classify"])
    t_start = time.perf_counter()
    try:
        response = graph.invoke(inputs, config=langfuse_invoke_config(callbacks))
    except ResponseError as e:
        _log_gigachat_error(e)
        raise

    t_spent = time.perf_counter() - t_start
    input_tokens, output_tokens = _extract_usage(usage_callback)

    if "final_answer" not in response:
        sources = []
        answer = None
    elif response["final_answer"].strip() == "Нет ответа":
        sources = []
        answer = settings["DUMMY_ANSWER"]
    else:
        answer, sources = extract_sources(response["final_answer"])

    return {
        "answer": answer,
        "reasoning": response.get("reasoning"),
        "sources": sources,
        "time": t_spent,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
    }


def run_ocr_pipeline(query: str, pages: list[str], task_id:UUID, user_id: str | None = None):
    inputs = {
        "question": query,
        "pages": pages,

        # For logging
        "task_id": task_id,
    }

    callbacks, usage_callback = _build_callbacks(task_id, user_id=user_id, tags=["customer-care-agent", "pipeline", "ocr"])
    t_start = time.perf_counter()
    try:
        response = graph_ocr_process.invoke(inputs, config=langfuse_invoke_config(callbacks))
    except ResponseError as e:
        _log_gigachat_error(e)
        raise

    t_spent = time.perf_counter() - t_start
    input_tokens, output_tokens = _extract_usage(usage_callback)

    if response["final_answer"].strip() == "Нет ответа":
        sources = []
        answer = settings["DUMMY_ANSWER"]
    else:
        answer, sources = extract_sources(response["final_answer"])

    return {
        "answer": answer,
        "reasoning": response.get("reasoning"),
        "justification": response.get("justification"),
        "classification_category": response.get("classification_category"),
        "sources": sources,
        "time": t_spent,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
    }
