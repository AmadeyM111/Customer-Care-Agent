from typing import Literal
from pydantic import BaseModel, Field

from app.customer_care_agent_pipeline.graph_precalc import JUDICIAL_HIERARCHY_RULES, NPA_HIERARCHY_RULES


def format_docs(docs):
    formatted = []
    for doc in docs:
        doc_name = doc.get("doc_name", "Неизвестный документ")
        seg_name = doc.get("segment_name", "Неизвестный сегмент")
        content = doc["content"].strip() if "content" in doc else doc["text"].strip()
        formatted.append(f"{content}\nИсточник: {doc_name} — {seg_name}")
    formatted = "\n\n".join(formatted)
    return formatted


def get_npa_weight(doc_name: str) -> int:
    """
    Возвращает вес для НПА. Чем выше вес, тем выше юридическая сила документа.

    100: Конституция РФ
    99: Международные договоры, соглашения, конвенции
    98: Федеральный конституционный закон
    97: ФЗ, кодексы
    96: Указы Президента РФ
    95: Распоряжения Президента РФ
    94: Постановления Правительства РФ
    93: Распоряжения Правительства РФ
    92: НПА Федеральных органов власти
    0: Остальное
    """
    doc_name = doc_name.lower()
    for check_function, weight in NPA_HIERARCHY_RULES:
        if check_function(doc_name):
            return weight
    return 0


def get_judicial_practice_weight(doc_name: str) -> int:
    """
    Возвращает вес для судебной практики. Чем выше вес, тем выше юридическая сила документа.

    --- ВЫСШИЕ СУДЫ ---
    50: Постановление Конституционного Суда РФ
    49: Определение/решение Конституционного Суда РФ
    48: Обзор практики Конституционного Cуда РФ
    47: Постановление Пленума ВС РФ / ВАС РФ
    46: Постановление Президиума ВС РФ / ВАС РФ
    45: Обзор практики/обобщение/письмо Президиума ВС РФ / ВАС РФ
    44: Прочие постановления ВС РФ / ВАС РФ
    43: Прочие определения/решения ВС РФ / ВАС РФ
    42: Прочие обзоры практики ВС РФ / ВАС РФ
    41: Определение/кассационное определение/решение коллегии (СК) ВС РФ / ВАС РФ

    --- НИЖЕСТОЯЩИЕ СУДЫ ---
    40: Кассационная инстанция (кассационные суды, арбитражные суды округов, суд по интеллектуальным правам)
    39: Апелляционная инстанция (апелляционные суды)

    0: Если не относится к вышестоящим категориям (подразумеваем, что в этом случае имеем дело с НПА)
    """
    doc_name = doc_name.lower()
    for check_function, weight in JUDICIAL_HIERARCHY_RULES:
        if check_function(doc_name):
            return weight
    return 0



class RewriteFormatter(BaseModel):
    """Используй этот инструмент для структурирования финального ответа."""

    queries: list[str] = Field(description="Список перефразированных запросов")


class HydeOutput(BaseModel):
    """Используй этот инструмент для структурирования финального ответа."""
    hyde_queries: list[str] = Field(description="Список гипотетических норм")


class DecomposeOutput(BaseModel):
    """Используй этот инструмент для структурирования финального ответа."""
    sub_queries: list[str] = Field(description="Список подвопросов")


class PowersFormatter(BaseModel):
    """Используй этот инструмент для структурирования ответа."""

    powers: list[str] = Field(
        description="Список полномочий доверенного лица, о которых идет речь в запросе пользователя."
    )


class SplitAnswer(BaseModel):
    """Структурированный ответ по доверенности."""
    reasoning: str = Field(
        description="Первая часть ответа: раздел АНАЛИЗ — аналитика и рассуждение до обоснования."
    )
    justification: str = Field(
        description=(
            "Вторая часть ответа: разделы ОБОСНОВАНИЕ, ЗАКЛЮЧЕНИЕ и ЦИТАТА. "
            "Раздел ЦИТАТА содержит БУКВАЛЬНУЮ дословную цитату из текста доверенности. "
            "СТРОГО ЗАПРЕЩЕНО перефразировать или добавлять слова в цитату."
        )
    )


class PageClassificationFormatter(BaseModel):
    """Используй этот инструмент для структурирования ответа."""

    page: Literal["1", "0"] = Field(
        description="Тип документа: 1, если документ является доверенностью или частью доверенности; 0, если документ не является доверенностью или ее частью."
    )


class QueryClassificationFormatter(BaseModel):
    """Используй этот инструмент для структурирования ответа."""
    explanation: str = Field(description="Пошаговое рассуждение-объяснение, почему запрос относится к тому или иному классу, для класса \"иной\" объясни, к какой категории этого класса относится запрос.")
    category: Literal["общеправовой", "по доверенности", "смешанный", "иной"]


class AnswerFormatter(BaseModel):
    """Используй этот инструмент для структурирования ответа."""

    explanation: str = Field(
        description='Пошаговое рассуждение-объяснение, почему запрос относится к тому или иному классу, для класса "иной" объясни, к какой категории этого класса относится запрос.'
    )
    category: Literal["общеправовой", "по доверенности", "смешанный", "иной"]
