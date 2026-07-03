import re

from app.customer_care_agent_pipeline.classification_rules import classify_attached_pages
from app.customer_care_agent_pipeline.graph_poa import graph_poa, classify_pages
from app.customer_care_agent_pipeline.states import AgentState
from app.customer_care_agent_pipeline.tools import PowersFormatter
from langgraph.graph import START, StateGraph, END
from app.customer_care_agent_pipeline.connectors import llm
from config.config import settings
from infrastructure.ecm.client import ecm_client
from infrastructure.ecm.schemas import ECMDocumentIn, ECMRetrieveRequest
from infrastructure.ocr.ocr import ocr_processor

from app.customer_care_agent_pipeline.graph_common import graph_common
from app.customer_care_agent_pipeline.prompts import MIXED_PROMPT
from tools.logger import LOGGER as logging
from tools.tasks import get_task

powers_extractor = llm.with_structured_output(PowersFormatter, include_raw=True).with_retry()


#_________________________________ШАГИ_ДО_OCR___________________________________________________________________________

def poa_validation(state: AgentState):
    documents = state.get("documents", [])

    match len(documents):
        case 0:
            return {"end": True, "final_answer": settings["POA_NO_DOC"]}
        case 1:
            return {"end": False}
        case _:
            return {"end": True, "final_answer": settings["POA_MULTIPLE_DOCS"]}


def download_files(state: AgentState):
    documents = state["documents"]
    documents = [
        ECMDocumentIn(id=document, attributes=["DocumentTitle"])
        for document in documents
    ]
    files = ecm_client.retrieve_files(ECMRetrieveRequest(documents=documents))[0]
    return {"upload_file": files.content}


def send_ocr(state: AgentState):
    upload_file = state["upload_file"]
    task_id = state["task_id"]
    ocr_result = ocr_processor.process_file(upload_file, task_id)
    return {"ocr_result": ocr_result}


#_________________________________ШАГИ_ПОСЛЕ_OCR________________________________________________________________________

def classify_document(state: AgentState):
    """
    Определяет тип документа по содержимому OCR и выбирает маршрут.

    Стратегия: Гибкая классификация на основе взвешенной уверенности (Hybrid Confidence-Based).
    1. Keyword detection (быстро, вес 30%)
    2. LLM page classification (точно, вес 50%)
    3. Document presence (контекст, вес 20%)

    Маршрут определяется по типу документа + начальной классификации вопроса:
       - доверенность + начальная "смешанный" → graph_mixed
       - доверенность + иначе → graph_poa
       - не доверенность → graph_common + attention_note
    """
    task_id = state.get("task_id")
    task = get_task(task_id)
    graph = task.meta.get("graph")

    if not graph:
        raise Exception(f"No pipeline found in meta, task_id: {task_id}")

    if graph != "auto":
        return {"ocr_route": graph}

    question = state.get("question", "")
    question_lower = question.lower()
    documents = state.get("documents", [])
    has_documents = bool(documents)
    pages = state.get("pages", [])
    attention_note = ""
    pages_classes = []

    page_override, page_attention_note = classify_attached_pages(question, pages)
    if page_override is False:
        return {
            "pages_classes": pages_classes,
            "classification_category": "по доверенности",
            "attention_note": page_attention_note or "",
            "final_answer": settings["POA_NO_DOC"],
            "ocr_route": "END",
        }

    # --- Веса уверенности (конфигурируемые) ---
    CONFIDENCE_KEYWORD_WEIGHT = settings.get("CONFIDENCE_KEYWORD_WEIGHT", 0.30)
    CONFIDENCE_LLM_WEIGHT = settings.get("CONFIDENCE_LLM_WEIGHT", 0.50)
    CONFIDENCE_DOC_WEIGHT = settings.get("CONFIDENCE_DOC_WEIGHT", 0.20)

    # Порог принятия решения (threshold)
    CLASSIFICATION_THRESHOLD = settings.get("CLASSIFICATION_THRESHOLD", 0.50)

    # --- Уровень 1: Keyword Detection (вес 30%) ---
    poa_keywords = settings.get("POA_KEYWORDS", [])
    doc_keywords = settings.get("DOC_KEYWORDS", [])

    keyword_poa_score = 0.0
    keyword_doc_score = 0.0

    # Проверка POA keywords в вопросе
    if any(kw in question_lower for kw in poa_keywords):
        keyword_poa_score = 1.0
        logging.info(f"Keyword detected: POA keyword found in question")

    # Проверка DOC keywords в вопросе
    if any(kw in question_lower for kw in doc_keywords):
        keyword_doc_score = 1.0
        logging.info(f"Keyword detected: DOC keyword found in question")

    # Проверка keywords в тексте документа (OCR)
    if pages:
        full_text = "\n".join(pages).lower()
        keyword_in_doc = any(kw in full_text for kw in poa_keywords)
        if keyword_in_doc:
            keyword_poa_score = 1.0  # Если слово в документе - сильный сигнал POA
            logging.info(f"Keyword detected: POA keyword found in document text")

    # --- Уровень 2: LLM Page Classification (вес 50%) ---
    llm_poa_score = 0.0

    if pages and len(pages) > 0:
        # Вызываем classify_pages только если есть контекст для анализа
        try:
            classify_result = classify_pages({"pages": pages})
            pages_classes = classify_result.get("pages_classes", [])
            ones_count = pages_classes.count("1")
            total_pages = len(pages_classes)

            if total_pages > 0:
                # LLM уверенность = процент страниц, классифицированных как доверенность
                llm_poa_score = ones_count / total_pages
                logging.info(f"LLM analysis: {ones_count}/{total_pages} pages classified as POA ({llm_poa_score:.2%})")
        except Exception as e:
            logging.warning(f"LLM classification failed: {e}")
            # Если LLM упал, считаем, что не POA (conservative approach)
            llm_poa_score = 0.0

    # --- Уровень 3: Document Presence Context (вес 20%) ---
    doc_poa_score = 0.0
    doc_general_score = 0.0

    if has_documents:
        # Если документы есть - повышаем уверенность в том, что это POA-запрос
        doc_poa_score = 0.7
        doc_general_score = 0.3
        logging.info(f"Document context: documents present")
    else:
        # Если документов нет - повышаем уверенность в общем вопросе
        doc_poa_score = 0.0
        doc_general_score = 0.8
        logging.info(f"Document context: no documents present")

    # --- Вычисление взвешенных оценок ---
    # Оценка для POA (доверенность)
    poa_weighted_score = (
        keyword_poa_score * CONFIDENCE_KEYWORD_WEIGHT +
        llm_poa_score * CONFIDENCE_LLM_WEIGHT +
        doc_poa_score * CONFIDENCE_DOC_WEIGHT
    )

    # Оценка для General (общеправовой)
    general_weighted_score = (
        keyword_doc_score * CONFIDENCE_KEYWORD_WEIGHT +
        (1.0 - llm_poa_score) * CONFIDENCE_LLM_WEIGHT +
        doc_general_score * CONFIDENCE_DOC_WEIGHT
    )

    # --- Принятие решения ---
    logging.info(f"Scores - POA: {poa_weighted_score:.2f}, General: {general_weighted_score:.2f}")

    is_poa = poa_weighted_score > general_weighted_score
    is_poa = is_poa or poa_weighted_score >= CLASSIFICATION_THRESHOLD

    # Специальная логика для случаев с "согласие" (ПЗ-1057003)
    # Если keyword "доверенн" есть в вопросе, но document является "согласием"
    # понижаем уверенность POA
    if ("соглас" in question_lower or "соглаш" in question_lower) and "довер" in question_lower:
        # Согласие != доверенность, делаем коррекцию
        if pages:
            full_text = "\n".join(pages).lower()
            if (
                "доверенн" not in full_text
                and "уполномо" not in full_text
                and (
                    "согласи" in full_text
                    or "соглаш" in full_text
                    or "волеизъявлен" in full_text
                )
            ):
                is_poa = False
                attention_note = "Обратите внимание: предоставлен документ 'согласие', а не доверенность. Требуется уточнение полномочий."
                logging.info(f"Consensus correction: 'согласие' detected, overriding to general")
            else:
                # Если в тексте есть признаки доверенности - оставляем LLM-решение
                pass
        else:
            is_poa = False
            attention_note = "Указано 'согласие', но документ не предоставлен для анализа. Требуется доверенность."

    # --- Определение маршрута ---
    classification_category = "по доверенности" if is_poa else "общеправовой"

    # Final route determination
    if is_poa:
        # Проверяем начальную классификацию вопроса
        initial_category = state.get("classification_category", "")

        # Если начальная классификация "по доверенности" -> чистый graph_poa
        if initial_category == "по доверенности":
            route = "graph_poa"
            logging.info(f"Final decision: POA -> graph_poa (initial category was POA)")
        else:
            # Если начальная была другая -> смешанный (POA + general)
            route = "graph_mixed"
            logging.info(f"Final decision: POA -> graph_mixed (mixed query)")
    else:
        route = "graph_common"
        # Безопасное получение настройки с default значением
        if not attention_note:
            attention_note = settings.get("OTHER_DOC_ATTENTION_NOTE", "")

    return {
        "pages_classes": pages_classes if pages else [],
        "classification_category": classification_category,
        "attention_note": attention_note,
        "ocr_route": route,
    }


def router_after_ocr(state: AgentState):
    """
    Маршрутизация после определения типа документа.

    Поддерживает гибкую классификацию через classify_document_hybrid.
    """
    route = state.get("ocr_route", "END")

    match route:
        case "graph_poa":
            return "graph_poa"
        case "graph_mixed":
            return "graph_mixed"
        case "graph_common":
            return "graph_common"
        case "END":
            return "END"
        case _:
            logging.error(f"Bad ocr route: {route}, task_id: {state.get('task_id')}")
            return "END"


#_________________________________ШАГИ_СМЕШАННОГО ПАЙПЛАЙНА_____________________________________________________________

def mixed_node(state: AgentState):
    """Обработка смешанных запросов. Сначала мы обрабатываем запрос как вопрос по доверенности, затем как общеправовой. После делаем запрос в гигачат, чтобы объединить два ответа в один."""
    question = state["question"]
    max_chars = settings.get("MIXED_MAX_ANSWER_CHARS", 3000)

    poa_result = graph_poa.invoke(state)
    result_auth = poa_result['final_answer']
    result_auth_raw = poa_result.get('raw_answer')
    poa_reasoning = poa_result.get('reasoning', '')

    if not result_auth_raw:
        result_auth_raw = result_auth

    result_general = graph_common.invoke(state)
    result_general, result_general_raw = result_general['final_answer'], result_general.get('raw_answer')

    if not result_general_raw:
        result_general_raw = result_general

    result_auth_prompt = result_auth[:max_chars]
    result_general_prompt = result_general[:max_chars]

    answer = llm.with_retry().invoke(MIXED_PROMPT.invoke({"query": question, "general_answer": f'ОБОСНОВАНИЕ\n{result_general_prompt}', "auth_answer": f'ОБОСНОВАНИЕ\n{result_auth_prompt}'})).content
    return {
        "final_answer": answer,
        "reasoning": poa_reasoning,
        "raw_answer": f'ОБЩЕПРАВОВОЙ\n{result_general_raw}\nДОВЕРЕННОСТЬ\n{result_auth_raw}'
    }


#_________________________________ПОСТРОЕНИЕ_ГРАФА______________________________________________________________________


def build_graph_ocr_process():
    # Build graph
    builder = StateGraph(AgentState)
    builder.add_node("classify_document", classify_document)

    builder.add_node("mixed_node", mixed_node)
    builder.add_node("graph_poa", graph_poa)
    builder.add_node("graph_common", graph_common)

    # Logic
    builder.add_edge(START, "classify_document")
    builder.add_conditional_edges(
        "classify_document",
        router_after_ocr,
        {
            "graph_poa": "graph_poa",
            "graph_mixed": "mixed_node",
            "graph_common": "graph_common",
            "END": END
        },
    )

    builder.add_edge("mixed_node", END)
    builder.add_edge("graph_common", END)
    # Add
    graph = builder.compile()
    return graph


def build_graph_ocr_send():
    builder = StateGraph(AgentState)
    builder.add_node("poa_validation", poa_validation)
    builder.add_node("download_files", download_files)
    builder.add_node("send_ocr", send_ocr)

    # Pipeline for POA
    builder.add_edge(START, "poa_validation")
    builder.add_conditional_edges(
        "poa_validation",
        lambda state: "END" if state["end"] else "download_files",
        {
            "download_files": "download_files",
            "END": END,
        },
    )
    builder.add_edge("download_files", "send_ocr")
    builder.add_edge("send_ocr", END)

    graph = builder.compile()
    return graph


graph_ocr_send = build_graph_ocr_send()
graph_ocr_process = build_graph_ocr_process()
