import json
import re
import traceback

from langchain_core.messages import SystemMessage, HumanMessage
from langgraph.constants import START, END
from langgraph.graph import StateGraph

from app.customer_care_agent_pipeline.connectors import llm, embeddings
from app.customer_care_agent_pipeline.prompts import POA_CLASSIFICATION_PROMPT, POA_POWERS_PROMPT
from app.customer_care_agent_pipeline.search import multi_search
from app.customer_care_agent_pipeline.states import AgentState
from app.customer_care_agent_pipeline.tools import PageClassificationFormatter, PowersFormatter, SplitAnswer
from config.config import settings
from tools.db_logging import save_error
from tools.logger import LOGGER as logging

def classify_pages(state: AgentState) -> dict:
    """Классификация каждой страницы: является частью доверенности (1) / не является (0)."""
    pages = state["pages"]
    classes: list[str] = []

    for page in pages:
        page_classificator = (
            POA_CLASSIFICATION_PROMPT
            | llm.with_structured_output(PageClassificationFormatter, include_raw=True).with_retry()
        )

        response = page_classificator.invoke({"doc": page[:2000]})

        if response.get("parsing_error") is None and response.get("parsed") is not None:
            answer = str(response["parsed"].page)
        else:
            logging.error(response.get("raw"))
            raw_content = getattr(response.get("raw"), "content", "") or ""
            digits = re.findall(r"\d", raw_content)
            answer = digits[0] if digits else "0"

        if answer not in {"1", "0"}:
            answer = "0"
        classes.append(answer)

    return {"pages_classes": classes}


def extract_doc_text(state: AgentState) -> dict:
    """По результатам классификации склеиваем страницы в единый текст доверенности."""
    pages = state["pages"]
    classes = state["pages_classes"]

    poas: list[str] = []
    i = 0

    while i < len(classes):
        if classes[i] != "1":
            i += 1
            continue

        parts: list[str] = []
        while i < len(classes) and classes[i] == "1":
            parts.append(pages[i])
            i += 1

        poas.append("\n".join(parts))

    document = "\n\n\n".join([p for p in poas if p.strip()])

    if document:
        return {"document": document}
    return {"final_answer": settings["POA_DUMMY_NO_DOC"]}


def extracted_text_router(state: AgentState) -> str:
    return "continue" if "document" in state else "end"


def extract_powers(state: AgentState) -> dict:
    """По запросу определяем список полномочий, на которые необходимо проверить доверенность."""
    question = state["question"]

    powers_extractor = (
        POA_POWERS_PROMPT
        | llm.with_structured_output(PowersFormatter, include_raw=True).with_retry()
    )
    response = powers_extractor.invoke({"question": question})

    if response.get("parsing_error") is None and response.get("parsed") is not None:
        powers = response["parsed"].powers
    else:
        logging.error(response.get("raw"))
        try:
            raw_content = getattr(response.get("raw"), "content", "") or ""
            powers = json.loads(re.findall(r"\[.+\]", raw_content)[0])
        except Exception as exc:
            logging.error(f"Got error extracting power: {exc}")
            error_info = {
                "error": str(exc),
                "traceback": traceback.format_exc(),
                "gigachat_response": getattr(response.get("raw"), "content", None),
            }
            save_error(error_data=error_info, task_id=state["task_id"])
            raise

    return {"powers": powers}


def search_principles(state: AgentState) -> dict:
    """В базе ищем примеры чеклистов проверки для полномочий."""
    powers = state["powers"]
    vectors = embeddings.embed_documents(powers)

    found: list[dict] = []
    bulk_size = settings.get("MULTI_BULK_SIZE", 3)

    for p_start in range(0, len(powers), bulk_size):
        ps = powers[p_start : p_start + bulk_size]
        vs = vectors[p_start : p_start + bulk_size]

        data = multi_search(
            search_queries=ps,
            vectors=vs,
            idx_name=settings["PRINCIPLES_IDX_NAME"],
            size=settings.get("MULTI_SIZE", 5),
            return_fields=["block", "powers", "text"],
        )
        for d in data:
            found.extend(d)

    formatted = [
        f"Категория «{f['block']}»\nПроверяемые полномочия: {f['powers']}\n{f['text']}"
        for f in found
    ]
    principles = "\n\n".join(sorted(set(formatted)))
    return {"principles": principles}


def final_answer(state: AgentState) -> dict:
    """Генерация финального ответа с structured output (SplitAnswer)."""
    document = state["document"]
    question = state["question"]
    principles = state["principles"]

    structured_llm = llm.with_structured_output(SplitAnswer, include_raw=True).with_retry()

    result = structured_llm.invoke(
        [
            SystemMessage(
                content=settings["POA_FINAL_ANSWER_SYSTEM_PROMPT"].format(
                    principles=principles,
                    dummy_unclear=settings["POA_DUMMY_UNCLEAR"],
                    dummy_no_doc=settings["POA_DUMMY_NO_DOC"],
                    dummy_multiple=settings["POA_DUMMY_MULTIPLE"],
                )
            ),
            HumanMessage(content=f"Запрос: {question}\nТекст доверенности: {document}"),
        ]
    )

    if result.get("parsed") is not None:
        response = result["parsed"]
        reasoning = response.reasoning
        justification = response.justification
    else:
        logging.warning("SplitAnswer parsing failed, falling back to marker split")
        raw_content = getattr(result.get("raw"), "content", "") or ""
        marker_pos = raw_content.find("ОБОСНОВАНИЕ")
        if marker_pos > 0:
            reasoning = raw_content[:marker_pos].strip()
            justification = raw_content[marker_pos:].strip()
        else:
            reasoning = ""
            justification = raw_content

    return {
        "reasoning": reasoning,
        "justification": justification,
        "final_answer": justification,
    }


def build_graph_poa():
    builder = StateGraph(AgentState)

    builder.add_node("classify_pages", classify_pages)
    builder.add_node("extract_doc_text", extract_doc_text)
    builder.add_node("extract_powers", extract_powers)
    builder.add_node("search_principles", search_principles)
    builder.add_node("final_generation", final_answer)

    builder.add_edge(START, "classify_pages")
    builder.add_edge("classify_pages", "extract_doc_text")
    builder.add_conditional_edges(
        "extract_doc_text",
        extracted_text_router,
        {"continue": "extract_powers", "end": END},
    )
    builder.add_edge("extract_powers", "search_principles")
    builder.add_edge("search_principles", "final_generation")
    builder.add_edge("final_generation", END)

    return builder.compile()


graph_poa = build_graph_poa()
