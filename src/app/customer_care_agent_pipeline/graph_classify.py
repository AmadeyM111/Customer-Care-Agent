import re

from langgraph.constants import START, END
from langgraph.graph import StateGraph

from app.customer_care_agent_pipeline.connectors import llm_classificator
from app.customer_care_agent_pipeline.classification_rules import apply_query_routing_rules
from app.customer_care_agent_pipeline.graph_common import graph_common
from app.customer_care_agent_pipeline.graph_ocr import graph_ocr_send
from app.customer_care_agent_pipeline.prompts import (
    CLASSIFICATION_PROMPT, )
from app.customer_care_agent_pipeline.states import AgentState
from app.customer_care_agent_pipeline.tools import QueryClassificationFormatter
from config.config import settings
from tools.tasks import update_task
from app.schema.message import ClassificationType

def _check_doc_keywords(question):
    """Проверяем, упоминаются ли в вопросе документы (не доверенность).
    Если да — перенаправляем в общеправовой + дисклеймер.
    """
    question_lower = question.lower()
    has_doc = any(kw in question_lower for kw in settings.get("DOC_KEYWORDS", []))
    has_poa = any(kw in question_lower for kw in settings["POA_KEYWORDS"])

    if has_doc and not has_poa:
        return "общеправовой", settings.get("OTHER_DOC_ATTENTION_NOTE", "")

    return None, ""


def _apply_doc_rules(question, documents):
    """Детерминированные правила маршрутизации до вызова LLM."""
    question_lower = (question or "").lower()
    has_doc = any(kw in question_lower for kw in settings.get("DOC_KEYWORDS", []))
    has_poa = any(kw in question_lower for kw in settings["POA_KEYWORDS"])
    if has_doc and documents and not has_poa:
        return "check_doc", ""

    routed_category, attention_note = apply_query_routing_rules(
        question=question,
        documents=documents,
        poa_keywords=settings["POA_KEYWORDS"],
        doc_keywords=settings.get("DOC_KEYWORDS", []),
        default_attention_note=settings.get("OTHER_DOC_ATTENTION_NOTE", ""),
    )
    if routed_category is not None:
        return routed_category, attention_note
    return "общеправовой", settings.get("OTHER_DOC_ATTENTION_NOTE", "")


def classify_query(state: AgentState):
    """Классифицируем запрос пользователя"""
    question = state["messages"][-1].content
    documents = state.get("documents", [])
    attention_note = ""

    routed_category, attention_note = apply_query_routing_rules(
        question=question,
        documents=documents,
        poa_keywords=settings["POA_KEYWORDS"],
        doc_keywords=settings.get("DOC_KEYWORDS", []),
        default_attention_note=settings.get("OTHER_DOC_ATTENTION_NOTE", ""),
    )
    if routed_category is not None:
        return {"classification_category": routed_category, "question": question, "attention_note": attention_note}

    question_lower = question.lower()

    classification_chain = (
            CLASSIFICATION_PROMPT
            | llm_classificator.with_structured_output(QueryClassificationFormatter, include_raw=True).with_retry()
    )
    classification = classification_chain.invoke({"query": question})

    if classification.get("parsed") is not None:
        category = classification["parsed"].category
    else:
        raw_content = getattr(classification.get("raw"), "content", "") or ""
        # Ищем category в JSON-поле "category", а не во всём тексте
        category_match = re.search(r'"category"\s*:\s*"([^"]+)"', raw_content)
        if category_match:
            candidate = category_match.group(1).strip()
            valid_categories = {"общеправовой", "по доверенности", "смешанный", "иной"}
            category = candidate if candidate in valid_categories else "общеправовой"
        else:
            category = "общеправовой"

    # Zero-tolerance fix: если LLM вернул "иной", но есть явные признаки доверенности —
    # переопределяем на "по доверенности"
    if category == "иной":
        has_poa = any(kw in question_lower for kw in settings["POA_KEYWORDS"])

        if has_poa and documents:
            category = "по доверенности"
        else:
            override_category, attention_note = _check_doc_keywords(question)
            if override_category:
                category = override_category

    return {"classification_category": category, "question": question, "attention_note": attention_note}


def router_after_classification(state: AgentState):
    """Роутер после классификации"""
    category = state["classification_category"]

    if category == "общеправовой":
        update_task(state["task_id"], {"graph": "graph_common", "classification_type": [ClassificationType.GENERAL_LAW]})
        return "graph_common"

    elif category == "по доверенности":
        update_task(state["task_id"], {"graph": "graph_poa", "classification_type": [ClassificationType.POWER_OF_ATTORNEY]})
        return "END" if settings.get("ONLY_CUSTOMER_CARE_AGENT", False) else "graph_poa"

    elif category == "смешанный":
        update_task(state["task_id"], {"graph": "graph_mixed", "classification_type": [ClassificationType.POWER_OF_ATTORNEY, ClassificationType.GENERAL_LAW]})
        return "graph_mixed"

    else:
        update_task(state["task_id"], {"classification_type": [ClassificationType.OTHER]})
        return "END"


def end_with_dummy_answer(_: AgentState) -> dict:
    return {"final_answer": settings["NO_CLASSIFY_DUMMY_ANSWER"]}


def build_graph():
    # build graph
    builder = StateGraph(AgentState)
    builder.add_node("classify_query", classify_query)
    builder.add_node("graph_common", graph_common)
    builder.add_node("send_ocr", graph_ocr_send)
    builder.add_node("end_with_dummy_answer", end_with_dummy_answer)

    # Logic
    # Classify query and start pipeline
    builder.add_edge(START, "classify_query")
    builder.add_conditional_edges(
        "classify_query",
        router_after_classification,
        {
            "graph_common": "graph_common",
            "graph_poa": "send_ocr",
            "graph_mixed": "send_ocr",
            "END": "end_with_dummy_answer",
        },
    )
    builder.add_edge("end_with_dummy_answer", END)

    built_graph = builder.compile()
    return built_graph


graph = build_graph()
