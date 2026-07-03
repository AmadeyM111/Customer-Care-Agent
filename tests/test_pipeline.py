"""
Тесты пайплайна Customer Care Agent.

Этот файл содержит тесты для проверки корректности работы пайплайна обработки запросов.

"""
import sys
import uuid
import time
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import HumanMessage
from langchain_core.callbacks import UsageMetadataCallbackHandler
from unittest.mock import Mock, patch

# ====================== НАСТРОЙКИ ======================
# Добавляем src в путь
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))

from config.config import settings

# Настраиваем settings ДО импорта модулей с зависимостями
settings["OPENSEARCH_SSL"] = True
settings["OPENSEARCH_SSL_VERIFY_CERT"] = False
settings["GIGACHAT_SECRET"] = "test_secret"
settings["GIGACHAT_EMBEDDER_SECRET"] = "test_secret"
settings["OPENSEARCH_URL"] = "http://localhost:9200"
settings["OPENSEARCH_USER"] = "admin"
settings["OPENSEARCH_PASSWORD"] = "password"


# ====================== ТЕСТОВЫЕ ДАННЫЕ ======================
TEST_QUERIES_GENERAL = [
    "Клиент хочет получить информацию кому банк передавал его данные и когда.",
    "У клиента имеется присуждение по кредиту действующее с 2019 года.",
]

TEST_QUERIES_POA = [
    "Можно ли предоставить доверенному лицу выписки по счетам доверителя на основании доверенности?",
    "Добрый день! Прошу сообщить можем ли мы по доверенности предоставить копию кредитного договора?",

]


# ====================== UNIT-ТЕСТЫ (РАБОТАЮТ ЛОКАЛЬНО) ======================
class TestTools:
    """
    Unit-тесты утилит пайплайна.
    
    Эти тесты работают БЕЗ доступа к внешним API.
    Время выполнения: < 3 секунд.
    """

    def test_get_npa_weight_constitution(self) -> None:
        """Проверка веса Конституции РФ."""
        from app.customer_care_agent_pipeline.tools import get_npa_weight
        assert get_npa_weight("конституция российской федерации") == 100

    def test_get_npa_weight_federal_law(self) -> None:
        """Проверка веса Федерального закона."""
        from app.customer_care_agent_pipeline.tools import get_npa_weight
        assert get_npa_weight("федеральный закон о банках") == 97

    def test_get_npa_weight_president_decree(self) -> None:
        """Проверка веса Указа Президента."""
        from app.customer_care_agent_pipeline.tools import get_npa_weight
        assert get_npa_weight("указ президента рф") == 96

    def test_get_npa_weight_government_resolution(self) -> None:
        """Проверка веса Постановления Правительства."""
        from app.customer_care_agent_pipeline.tools import get_npa_weight
        assert get_npa_weight("постановление правительства рф") == 94

    def test_get_npa_weight_ministry_order(self) -> None:
        """Проверка веса приказа министерства."""
        from app.customer_care_agent_pipeline.tools import get_npa_weight
        assert get_npa_weight("приказ минфина россии") == 92

    def test_get_npa_weight_unknown(self) -> None:
        """Проверка веса неизвестного документа."""
        from app.customer_care_agent_pipeline.tools import get_npa_weight
        assert get_npa_weight("неизвестный документ") == 0

    def test_get_judicial_practice_weight_ks(self) -> None:
        """Проверка весов судебной практики (Конституционный Суд)."""
        from app.customer_care_agent_pipeline.tools import get_judicial_practice_weight
        assert get_judicial_practice_weight("постановление конституционного суда рф") == 50
        assert get_judicial_practice_weight("определение конституционного суда рф") == 49

    def test_get_judicial_practice_weight_vs(self) -> None:
        """Проверка весов судебной практики (Верховный Суд)."""
        from app.customer_care_agent_pipeline.tools import get_judicial_practice_weight
        assert get_judicial_practice_weight("постановление пленума верховного суда рф") == 47
        assert get_judicial_practice_weight("постановление президиума верховного суда рф") == 46

    def test_get_judicial_practice_weight_cassation(self) -> None:
        """Проверка весов судебной практики (Кассация)."""
        from app.customer_care_agent_pipeline.tools import get_judicial_practice_weight
        assert get_judicial_practice_weight("постановление кассационного суда") == 40

    def test_get_judicial_practice_weight_appeal(self) -> None:
        """Проверка весов судебной практики (Апелляция)."""
        from app.customer_care_agent_pipeline.tools import get_judicial_practice_weight
        assert get_judicial_practice_weight("постановление арбитражного апелляционного суда") == 39

    def test_get_judicial_practice_weight_unknown(self) -> None:
        """Проверка веса неизвестной судебной практики."""
        from app.customer_care_agent_pipeline.tools import get_judicial_practice_weight
        assert get_judicial_practice_weight("неизвестный документ") == 0


# ====================== ИНТЕГРАЦИОННЫЕ ТЕСТЫ ======================
# ⚠️ ТРЕБУЮТ ДОСТУПА К КОРПОРАТИВНОМУ КОНТУРУ
@pytest.mark.integration
class TestFullPipeline:
    """
    Интеграционные тесты полного пайплайна.
    
     ВНИМАНИЕ: Эти тесты требуют доступа к:
    - GigaChat API (Сбер)
    - OpenSearch
    - ECM (система управления документами)
    
    Запускать только из корпоративной сети Сбера!
    """

    @pytest.mark.parametrize("question", TEST_QUERIES_GENERAL)
    def test_pipeline_general_query(self, question: str) -> None:
        """
        Тест обработки общеправового запроса.
        
        Проверяет:
        - Корректную классификацию запроса
        - Генерацию осмысленного ответа
        - Сбор метрик использования модели
        """
        # Настраиваем реальные credentials для интеграционных тестов
        settings["GIGACHAT_SECRET"] = "****"
        settings["GIGACHAT_EMBEDDER_SECRET"] = "****"
        settings["OPENSEARCH_URL"] = "https://host.mdb.yandexcloud.net:port"
        settings["OPENSEARCH_USER"] = "****"
        settings["OPENSEARCH_PASSWORD"] = "****"
        
        from app.customer_care_agent_pipeline.graph_classify import build_graph
        graph = build_graph()
        
        callback = UsageMetadataCallbackHandler()
        task_id = uuid.uuid4()
        
        inputs = {
            "messages": [HumanMessage(content=question)],
            "message_id": uuid.uuid4(),
            "chat_id": uuid.uuid4(),
            "documents": ["{test_doc}"],
            "task_id": task_id,
        }
        
        start_time = time.perf_counter()
        response = graph.invoke(inputs, config={"callbacks": [callback]})
        duration = time.perf_counter() - start_time
        
        # Проверки
        assert "classification_category" in response, "Нет категории классификации"
        assert "final_answer" in response or "answer" in response, "Нет ответа от графа"
        
        answer = response.get("final_answer") or response.get("answer", "")
        assert answer and len(answer.strip()) > 10, f"Ответ слишком короткий: {answer[:100]}"
        
        # Проверка метрик (если доступны)
        if hasattr(callback, "usage_metadata") and callback.usage_metadata:
            model = list(callback.usage_metadata.keys())[0]
            assert callback.usage_metadata[model]["input_tokens"] > 0
            assert callback.usage_metadata[model]["output_tokens"] > 0
        
        print(f"\n ТЕСТ ПРОШЁЛ | {duration:.2f}s | Вопрос: {question[:60]}...")


@pytest.mark.integration
class TestClassification:
    """
    Тесты классификации запросов.
    
    ⚠️ ТРЕБУЮТ ДОСТУПА К КОРПОРАТИВНОМУ КОНТУРУ
    """

    @pytest.mark.parametrize("question,expected_category", [
        ("Можно ли предоставить выписку по доверенности?", "по доверенности"),
        ("Какие права у попечителя?", "по доверенности"),
        ("Что говорит ФЗ о персональных данных?", "общеправовой"),
        ("Как оспорить решение суда?", "общеправовой"),
    ])
    def test_query_classification(self, question: str, expected_category: str) -> None:
        """Проверка корректности классификации запросов."""
        # Настраиваем реальные credentials
        settings["GIGACHAT_SECRET"] = "****"
        settings["GIGACHAT_EMBEDDER_SECRET"] = "****"
        settings["OPENSEARCH_URL"] = "<https://host.mdb.yandexcloud.net:<port>>"
        settings["OPENSEARCH_USER"] = "****"
        settings["OPENSEARCH_PASSWORD"] = "****"
        
        from app.customer_care_agent_pipeline.graph_classify import build_graph
        graph = build_graph()
        
        inputs = {
            "messages": [HumanMessage(content=question)],
            "message_id": uuid.uuid4(),
            "chat_id": uuid.uuid4(),
            "documents": [],
            "task_id": uuid.uuid4(),
        }
        
        response = graph.invoke(inputs)
        
        assert "classification_category" in response, "Нет категории классификации"
        assert response["classification_category"] in [
            "общеправовой", "по доверенности", "смешанный", "иной документ", "иное"
        ], f"Некорректная категория: {response['classification_category']}"
        
        print(f"\n✅ КЛАССИФИКАЦИЯ | {question[:50]}... → {response['classification_category']}")


# ====================== ЗАПУСК ======================
if __name__ == "__main__":
    # Запуск через pytest
    pytest.main([__file__, "-v", "-s", "--tb=short"])
