import re

from app.customer_care_agent_pipeline.connectors import llm
from app.customer_care_agent_pipeline.prompts import DECOMPOSE_PROMPT, RAG_PROMPT
from app.customer_care_agent_pipeline.search_graph import graph_search
from app.customer_care_agent_pipeline.states import AgentState
from app.customer_care_agent_pipeline.tools import DecomposeOutput, format_docs
from config.config import settings

from langgraph.constants import START, END
from langgraph.graph import StateGraph
from app.customer_care_agent_pipeline.search_graph import hierarchical_reranking



def search_node(state: AgentState):
    question = state['question']
    queries = state['sub_queries']
    search_results = dict()
    search_results[question] = graph_search.invoke(
        {
            "query": question,
            "task_id": state['task_id'],
        }
    )['docs']
    for q in queries:
        if q != question:
            search_results[q] = graph_search.invoke({"query": q, "task_id":state['task_id']})['docs']
    return {"search_results": search_results}


def main_reranking(state: AgentState):
    question = state["question"]
    search_results = state["search_results"]
    docs = []
    ids = set()
    docs.extend(search_results[question])
    ids.update([c['doc_id'] for c in search_results[question]])
    for k, v in search_results.items():
        if k != question:
            for c in v:
                if c['doc_id'] not in ids:
                    docs.append(c)
                    ids.add(c['doc_id'])
    return {"docs": docs}


def decompose_query(state: AgentState):
    question = state['question']
    decompose_chain = DECOMPOSE_PROMPT | llm.with_structured_output(DecomposeOutput).with_retry()
    result = decompose_chain.invoke({"question": question})
    sub_queries = result.sub_queries if result else [question]
    return {"sub_queries": sub_queries}


def generate_answer(state: AgentState):
    question = state["question"]
    docs = state["docs"]
    attention_note = state.get("attention_note", "")

    max_context_chars = settings.get("MAX_RAG_CONTEXT_CHARS", 50000)
    context = format_docs(docs)[:max_context_chars]

    # Если запрос пришёл через OCR (pages в стейте) и документ оказался не доверенностью —
    # просим LLM ответить по общеправовой базе, игнорируя упоминание документов.
    # Если запрос пришёл из "иной" → общеправовой (без OCR) — оставляем шаблон
    # "Требуется анализ" активным, чтобы LLM сам решил, можно ли ответить без документов.
    docs_processed = bool(state.get("pages"))
    rag_question = question
    if attention_note and docs_processed:
        rag_question = (
            f"{question}\n\n"
            "ВАЖНО: ответь на вопрос на основе общеправовой базы знаний. "
            "Игнорируй упоминание вложенных документов в вопросе — "
            "шаблон «Требуется анализ» НЕ применяй."
        )

    answer = llm.with_retry().invoke(RAG_PROMPT.invoke({"question": rag_question, "context": context}))

    if "нет ответа" in answer.content.lower():
        answer = settings["INSUFFICIENT_INFO_ANSWER"]
    elif "требуется анализ" in answer.content.lower() and not docs_processed:
        answer = settings["DOCUMENT_ANALYSIS_ANSWER"]
    else:
        answer = answer.content
    post_processed_answer = re.sub(r'АНАЛИЗ.+ОБОСНОВАНИЕ', '', answer, flags=re.DOTALL | re.MULTILINE)

    if attention_note:
        post_processed_answer = f"{attention_note}\n\n{post_processed_answer}"

    return {"final_answer": post_processed_answer, "context": context}
    


def build_graph_common():
    builder = StateGraph(AgentState)
    builder.add_node("decompose_query", decompose_query)
    builder.add_node("search_node", search_node)
    builder.add_node("main_reranking", main_reranking)
    builder.add_node("hierarchical_reranking", hierarchical_reranking)
    builder.add_node("generate_answer", generate_answer)

    # Pipeline for default questions
    builder.add_edge(START, "decompose_query")
    builder.add_edge("decompose_query", "search_node")
    builder.add_edge("search_node", "main_reranking")
    builder.add_edge("main_reranking", "hierarchical_reranking")
    builder.add_edge("hierarchical_reranking", "generate_answer")
    builder.add_edge("generate_answer", END)

    graph = builder.compile()
    return graph


graph_common = build_graph_common()
