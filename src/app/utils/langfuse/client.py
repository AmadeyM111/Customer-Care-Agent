import os
from typing import Any

from dotenv import load_dotenv
from langfuse import Langfuse
from langfuse.langchain import CallbackHandler

load_dotenv()

_TRUTHY_VALUES = ("true", "1", "yes")

# Слаг проекта в Langfuse (промпты) и имя корневого трейса по умолчанию (@observe / root()).
PROJECT_NAME = os.getenv("PROJECT_NAME", "customer-care-agent")

langfuse = Langfuse(
    public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
    secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
    base_url=os.getenv("LANGFUSE_BASE_URL") or os.getenv("LANGFUSE_HOST"),
    environment=os.getenv("LANGFUSE_ENVIRONMENT", "dev"),
    tracing_enabled=(os.getenv("LANGFUSE_ENABLED") or "").lower() in _TRUTHY_VALUES,
)


def get_langfuse_callback(
    *,
    trace_name: str | None = PROJECT_NAME,
    session_id: str | None = None,
    user_id: str | None = None,
    tags: list[str] | None = None,
    metadata: dict | None = None,
):
    """Build a Langfuse LangChain callback handler for a single request."""
    if not ((os.getenv("LANGFUSE_ENABLED") or "").lower() in _TRUTHY_VALUES):
        return None

    trace_context = {}
    if trace_name:
        trace_context["name"] = trace_name
    if session_id is not None:
        trace_context["session_id"] = session_id
    if user_id is not None:
        trace_context["user_id"] = user_id
    if tags:
        trace_context["tags"] = tags
    if metadata:
        trace_context["metadata"] = metadata

    callback_kwargs = {
        "public_key": os.getenv("LANGFUSE_PUBLIC_KEY"),
        "update_trace": True,
    }
    if trace_context:
        callback_kwargs["trace_context"] = trace_context

    return CallbackHandler(**callback_kwargs)


def langfuse_invoke_config(
    callbacks: list[Any],
    *,
    trace_name: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Config для invoke рядом с get_langfuse_callback: имя корневого трейса = config.run_name → CallbackHandler."""
    cfg: dict[str, Any] = {
        "callbacks": callbacks,
        "run_name": trace_name or PROJECT_NAME,
    }
    cfg.update(extra)
    return cfg
