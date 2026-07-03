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
from app.customer_care_agent_pipeline.tools import PageClassificationFormatter, PowersFormatter
from config.config import settings
from tools.db_logging import save_error
from tools.logger import LOGGER as logging


def classify_pages(state: AgentState):
    """Выполняем классификацию каждой страницы документа на "является частью доверенности/не является частью доверенности"."""
    pages = state["pages"]
    classes = []
    for page in pages:
        page_classificator = POA_CLASSIFICATION_PROMPT | llm.with_structured_output(
            PageClassificationFormatter, include_raw=True
        ).with_retry()

        response = page_classificator.invoke({"doc": page[:2000]})
        if response["parsing_error"] is None:
            answer = response["parsed"].page
        else:
            logging.error(response["raw"])
            answer = re.findall(r"\d", response["raw"].content)[0]
        if answer not in ["1", "0"]:
            answer = "0"
        classes.append(answer)
    return {"pages_classes": classes}


def extract_doc_text(state: AgentState):
    """По результатам классификации склеиваем страницы в единый текст доверенности."""
    pages = state["pages"]
    classes = state["pages_classes"]
    poas = []
    i = 0
    while i < len(classes):
        poa = ""
        if classes[i] == "1":
            poa += pages[i] + "\n"
            j = i + 1
            while j < len(classes):
                if classes[j] == "1":
                    poa += pages[j] + "\n"
                    j += 1
                else:
                    break
            poas.append(poa)
            i = j
        i += 1
    document = "\n\n\n".join(poas)
    if document != "":
        return {"document": document}
    else:
        return {"final_answer": settings["POA_DUMMY_NO_DOC"]}


def extracted_text_router(state: AgentState):
    if "document" in state:
        return "continue"
    else:
        return "end"


def extract_powers(state: AgentState):
    """По запросу определяем список полномочий, на которые необходимо проверить доверенность."""
    question = state["question"]
    powers_extractor = POA_POWERS_PROMPT | llm.with_structured_output(
        PowersFormatter, include_raw=True
    ).with_retry()
    response = powers_extractor.invoke({"question": question})

    if response["parsing_error"] is None:
        powers = response["parsed"].powers
    else:
        logging.error(response["raw"])
        try:
            powers = json.loads(re.findall(r"\[.+\]", response["raw"].content)[0])
        except Exception as exc:
            logging.error(f"Got error extracting power: {exc}")
            error_info = {
                "error": str(exc),
                "traceback": traceback.format_exc(),
                "gigachat_response": response["raw"].content,
            }
            save_error(error_data=error_info, task_id=state["task_id"])
            raise

    return {"powers": powers}


def search_principles(state: AgentState):
    """В базе ищем примеры чеклистов проверки для полномочий."""
    powers = state["powers"]
    vectors = embeddings.embed_documents(powers)
    found = []
    bulk_size = settings.get("MULTI_BULK_SIZE", 3)
    for p_start in range(0, len(powers), bulk_size):
        ps = powers[p_start: p_start + bulk_size]
        vs = vectors[p_start: p_start + bulk_size]
        data = multi_search(
            search_queries=ps,
            vectors=vs,
            idx_name=settings["PRINCIPLES_IDX_NAME"],
            size=settings.get("MULTI_SIZE", 5),
            return_fields=["block", "powers", "text"],
        )
        for d in data:
            found.extend(d)

    found = [
        f"Категория «{f['block']}»\nПроверяемые полномочия: {f['powers']}\n    {f['text']}"
        for f in found
    ]
    found_str = "\n\n".join(set(found))
    # print(found_str)
    return {"principles": found_str}


def final_answer(state: AgentState):
    """Генерация финального ответа."""
    # print('GENERATING FINAL ANSWER')
    document = state["document"]
    question = state["question"]
    principles = state["principles"]
    answer = llm.with_retry().invoke(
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
    ).content
    return {"final_answer": answer}


def build_graph_poa():
    # Build graph
    builder = StateGraph(AgentState)

    builder.add_node("classify_pages", classify_pages)
    builder.add_node("extract_doc_text", extract_doc_text)
    builder.add_node("extract_powers", extract_powers)
    builder.add_node("search_principles", search_principles)
    builder.add_node("final_generation", final_answer)

    # Logic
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

    # Add
    graph = builder.compile()
    return graph

graph_poa = build_graph_poa()