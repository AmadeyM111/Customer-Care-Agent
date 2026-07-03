import json
import logging
import re
import traceback
import uuid
from typing import Annotated
from operator import add

from langchain_core.output_parsers import StrOutputParser

from app.customer_care_agent_pipeline.connectors import llm, embeddings
from app.customer_care_agent_pipeline.prompts import REWRITE_PROMPT, HYDE_PROMPT
from app.customer_care_agent_pipeline.rank import reverse_rank
from app.customer_care_agent_pipeline.search import text_search, vector_search
from app.customer_care_agent_pipeline.tools import get_judicial_practice_weight, RewriteFormatter, get_npa_weight
from config.config import settings
from langgraph.constants import START, END
from langgraph.graph import MessagesState, StateGraph

from tools.db_logging import save_error


class SearchAgentState(MessagesState):
    query: str
    paraphrased_queries: list[str]
    hyde_queries: list[str]
    text_queries: list[str]
    vector_queries: list[str]
    candidates: Annotated[list, add]
    docs: list[dict]

    # For logging
    task_id: uuid.UUID


def paraphrase_query(state: SearchAgentState):
    query = state['query']
    question_rewriter = REWRITE_PROMPT | llm.with_structured_output(RewriteFormatter).with_retry()
    result = question_rewriter.invoke({"question": query})
    queries = result.queries if result else [query]
    return {"paraphrased_queries": queries}


def get_hyde_answer(state: SearchAgentState):
    query = state["query"]
    hyde_chain = HYDE_PROMPT | llm.with_retry() | StrOutputParser()
    resp = hyde_chain.invoke({"question": query})
    json_match = re.search(r'\{.*\}', resp, re.DOTALL)
    if json_match:
        try:
            result = json.loads(json_match.group())
            hyde_queries = result.get('hyde_queries', [])
        except Exception as exc:
            logging.warning(f"Error in get_hyde_answer LLM response parser: {exc}")
            error_info = {
                "response": resp,
                "json_match": json_match.group(),
                "error": str(exc),
                "traceback": traceback.format_exc()
            }
            save_error(error_info, task_id=state["task_id"])
            hyde_queries = []
    else:
        hyde_queries = [resp]
    return {"hyde_queries": hyde_queries}


def prepare_search_inputs(state: SearchAgentState):
    query = state["query"]

    paraphrased_queries = state.get("paraphrased_queries", [])
    hyde_queries = state.get("hyde_queries", [])

    text_queries = [query]
    text_queries.extend(paraphrased_queries)
    text_queries.extend(hyde_queries)

    # убираем дубликаты
    text_queries = list(dict.fromkeys(text_queries))

    vector_queries = [query]
    vector_queries.extend(paraphrased_queries)
    vector_queries.extend(hyde_queries)

    # убираем дубликаты
    vector_queries = list(dict.fromkeys(vector_queries))

    return {"text_queries": text_queries, "vector_queries": vector_queries}


def text_retrieve(state: SearchAgentState):
    """Векторный поиск по трем полям: тексту чанка, саммари чанка и вопросу
    саммари и вопрос были сгенерированы гигачатом - логика индекса рагатула"""
    candidates = []
    queries = list(state["text_queries"])
    bulk_size = 10
    for q_start in range(0, len(queries), bulk_size):
        qs = queries[q_start:q_start + bulk_size]
        res_text = text_search(
            qs,
            settings["SEGMENTS_IDX_NAME"],
            search_fields=["doc_name", "text", "summary", "question"],
            top_n=20,
        )
        candidates.extend(res_text)

    return {"candidates": candidates}


def vector_retrieve(state: SearchAgentState):
    """Векторный поиск по трем полям: тексту чанка, саммари чанка и вопросу
    саммари и вопрос были сгенерированы гигачатом - логика индекса рагатула"""
    candidates = []
    queries = list(state["vector_queries"])
    vectors = embeddings.embed_documents(queries)

    bulk_size = 3
    for q_start in range(0, len(vectors), bulk_size):
        vs = vectors[q_start:q_start + bulk_size]
        res_text = vector_search(
            vs,
            settings["SEGMENTS_IDX_NAME"],
            search_fields=["text_vect", "summary_vect", "question_vect"],
            size=30
        )
        candidates.extend(res_text)

    return {"candidates": candidates}


def reranking(state: SearchAgentState):
    total = sum(len(chunk) for chunk in state["candidates"])
    candidates = [
        [c for c in chunk if c.get("doc_id") and c.get("text")]
        for chunk in state["candidates"]
    ]
    valid = sum(len(chunk) for chunk in candidates)
    if total != valid:
        logging.warning(f"Отброшено {total - valid} из {total} чанков (нет doc_id/text)")
    ranked = reverse_rank(
        candidates,
        hash_f=lambda x: f"{x.get('doc_id')}_{x.get('segment_name')}"
    )
    return {"docs": ranked[:20]}


def hierarchical_reranking(state: SearchAgentState):
    """
    Узел для переранжирования документов на основе их юридической иерархии.

    Сначала идут НПА, затем судебная практика.
    Внутри каждой группы документы отсортированы по юридической силе.
    """
    docs = state["docs"]
    npa_docs = []
    judicial_practice_docs = []
    for doc in docs:
        doc_name = doc.get("doc_name", "")
        judicial_practice_weight = get_judicial_practice_weight(doc_name)
        if judicial_practice_weight > 0:
            judicial_practice_docs.append((doc, judicial_practice_weight))
        else:
            npa_docs.append(doc)
    sorted_npa = sorted(npa_docs, key=lambda d: get_npa_weight(d.get("doc_name", "")), reverse=True)
    sorted_judicial_tuples = sorted(judicial_practice_docs, key=lambda item: item[1], reverse=True)
    sorted_judicial = [doc for doc, weight in sorted_judicial_tuples]
    final_sorted_docs = sorted_npa + sorted_judicial

    return {"docs": final_sorted_docs}


search_workflow = StateGraph(SearchAgentState)
search_workflow.add_node("paraphrase_query", paraphrase_query)
search_workflow.add_node("hyde_query", get_hyde_answer)
search_workflow.add_node("prepare_search_inputs", prepare_search_inputs)
search_workflow.add_node("text_retrieve", text_retrieve)
search_workflow.add_node("vector_retrieve", vector_retrieve)
search_workflow.add_node("reranking", reranking)
search_workflow.add_node("hierarchical_reranking", hierarchical_reranking)

search_workflow.add_edge(START, "paraphrase_query")
search_workflow.add_edge(START, "hyde_query")

search_workflow.add_edge("hyde_query", "prepare_search_inputs")
search_workflow.add_edge("paraphrase_query", "prepare_search_inputs")

search_workflow.add_edge("prepare_search_inputs", "text_retrieve")
search_workflow.add_edge("text_retrieve", "vector_retrieve")

search_workflow.add_edge("vector_retrieve", "reranking")
search_workflow.add_edge("reranking", "hierarchical_reranking")
search_workflow.add_edge("hierarchical_reranking", END)

graph_search = search_workflow.compile()