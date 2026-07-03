import re
from typing import List, Annotated, Dict
from operator import add

from langgraph.graph import StateGraph, END, MessagesState, START

from config.config import SEGMENTS_IDX_NAME_SHORT, DOCUMENT_IDX_NAME_SHORT
from app.customer_care_agent_pipeline.connectors import llm, embeddings
from app.customer_care_agent_pipeline.prompts import REWRITE_PROMPT, HYDE_PROMPT
from app.customer_care_agent_pipeline.tools import RewriteFormatter, HydeOutput, get_judicial_practice_weight, get_npa_weight
from app.customer_care_agent_pipeline.search import text_search, vector_search, get_documents, search
from app.customer_care_agent_pipeline.rank import reverse_rank


class SearchAgentState(MessagesState):
    query: str
    paraphrased_queries: RewriteFormatter
    hyde_queries: List[str]
    candidates: Annotated[list, add]
    docs: List[Dict]


def paraphrase_query(state: SearchAgentState):
    """Перефразируем запрос, то есть генерируем несколько поисковых запросов."""
    query = state["query"]
    question_rewriter = REWRITE_PROMPT | llm.with_structured_output(RewriteFormatter)
    queries = question_rewriter.invoke({"question": query})
    return {"paraphrased_queries": queries}


def get_hyde_answer(state: SearchAgentState):
    """Генерируем гипотетические нормы для поиска."""
    query = state["query"]
    paraphrased_queries = state.get("paraphrased_queries")
    queries = [query] + (paraphrased_queries.queries if paraphrased_queries else [])
    hyde_generator = HYDE_PROMPT | llm
    hyde_queries = []
    for q in queries:
        try:
            hqs = hyde_generator.invoke({"question": q}).content
            hqs = re.sub(r"<br/?>", "", hqs)
            titles = re.findall("<title>(.+?)</title>", hqs, flags=re.DOTALL | re.MULTILINE)
            texts = re.findall("<text>(.+?)</text>", hqs, flags=re.DOTALL | re.MULTILINE)
            hyde_queries.extend(
                [{"title": titles[i], "text": texts[i]} for i in range(len(titles))]
            )
        except Exception:
            pass
    return {"hyde_queries": hyde_queries}


def text_retrieve(state: SearchAgentState):
    queries = [state["query"]]
    paraphrased_queries = state.get("paraphrased_queries")
    if paraphrased_queries:
        queries.extend(paraphrased_queries.queries)
    candidates = []
    for q_start in range(0, len(queries), 10):
        qs = queries[q_start : q_start + 10]
        res = text_search(
            qs,
            SEGMENTS_IDX_NAME_SHORT,
            search_fields=["doc_name", "text", "summary", "question"],
            top_n=20,
        )
        candidates.extend(res)
    return {"candidates": candidates}


def vector_retrieve(state: SearchAgentState):
    queries = [state["query"]]
    hyde_queries = state.get("hyde_queries", [])
    if hyde_queries:
        queries.extend([q["text"] for q in hyde_queries if isinstance(q, dict)])
    vectors = embeddings.embed_documents(queries)
    candidates = []
    for q_start in range(0, len(vectors), 3):
        vs = vectors[q_start : q_start + 3]
        res = vector_search(
            vs,
            SEGMENTS_IDX_NAME_SHORT,
            search_fields=["text_vect", "summary_vect", "question_vect"],
            size=30,
        )
        candidates.extend(res)
    return {"candidates": candidates}


def reranking(state: SearchAgentState):
    """Переранжирование сегментов по частотности встречаемости сегментов с одним doc_id."""
    candidates = state["candidates"]
    ranked = reverse_rank(candidates, hash_f=lambda x: x.get("doc_id", ""))

    ids = [s["doc_id"] for s in ranked]
    docs = get_documents(ids, idx_name=DOCUMENT_IDX_NAME_SHORT)[:10]
    new_docs = [ranked[i] if len(doc.get("content", "")) > 150000 else doc for i, doc in enumerate(docs)]
    return {"docs": new_docs}


def hierarchical_reranking(state: SearchAgentState):
    """Переранжирование документов на основе юридической иерархии."""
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
    return {"docs": sorted_npa + sorted_judicial}


def compile_graph():
    """Собираем граф поиска v2."""
    search_workflow = StateGraph(SearchAgentState)
    search_workflow.add_node("paraphrase_query", paraphrase_query)
    search_workflow.add_node("hyde_query", get_hyde_answer)
    search_workflow.add_node("text_retrieve", text_retrieve)
    search_workflow.add_node("vector_retrieve", vector_retrieve)
    search_workflow.add_node("reranking", reranking)
    search_workflow.add_node("hierarchical_reranking", hierarchical_reranking)

    search_workflow.add_edge(START, "paraphrase_query")
    search_workflow.add_edge(START, "hyde_query")

    search_workflow.add_edge("paraphrase_query", "text_retrieve")
    search_workflow.add_edge("hyde_query", "vector_retrieve")

    search_workflow.add_edge("text_retrieve", "reranking")
    search_workflow.add_edge("vector_retrieve", "reranking")

    search_workflow.add_edge("reranking", "hierarchical_reranking")
    search_workflow.add_edge("hierarchical_reranking", END)

    graph = search_workflow.compile()
    return graph
