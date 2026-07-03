"""E2E-тесты пайплайна Customer Care Agent."""
import sys
import uuid
import time
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage

# --- Настройки ---
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

# Загружаем .env из корня проекта
ROOT = Path(__file__).parent.parent
load_dotenv(ROOT / ".env")

from config.config import settings
import os

settings["OPENSEARCH_SSL"] = True
settings["OPENSEARCH_SSL_VERIFY_CERT"] = False
settings["GIGACHAT_SECRET"] = os.environ["GIGACHAT_SECRET"]
settings["GIGACHAT_EMBEDDER_SECRET"] = os.environ.get("GIGACHAT_EMBEDDER_SECRET", os.environ["GIGACHAT_SECRET"])
settings["OPENSEARCH_URL"] = os.environ["OPENSEARCH_URL"]
settings["OPENSEARCH_USER"] = os.environ["OPENSEARCH_USER"]
settings["OPENSEARCH_PASSWORD"] = os.environ["OPENSEARCH_PASSWORD"]
settings["GIGACHAT_VERIFY_SSL_CERTS"] = os.environ.get("GIGACHAT_VERIFY_SSL_CERTS", "true").lower() == "true"
settings["GIGACHAT_CERT"] = str(ROOT / os.environ["GIGACHAT_CERT"]) if os.environ.get("GIGACHAT_CERT") else None
settings["GIGACHAT_EMBEDDER_CERT"] = str(ROOT / os.environ["GIGACHAT_EMBEDDER_CERT"]) if os.environ.get("GIGACHAT_EMBEDDER_CERT") else None

# --- Тестовые запросы ---


"""
TEST_REQUESTS = [
    "Клиент действует по доверенности и просит подтвердить, почему объект недвижимости в залоге у банка по ипотечному договору, несмотря на судебное решение. Есть ли риски для банка, если мы откажем и направим к заемщику по кредиту?",
    "Клиент хочет получить информацию кому банк передавал его данные и когда. Клиент ссылается на закон о персональных данных 14 ст 152фз. Просьба уточнить есть ли у банка необходимость о предоставлении подобной информации и какие риски для банка если предоставим клиенту стандартный ответ?",
    "Клиенту выставлена комиссия за Пакет услуг. В отношении клиента введена процедура реализации имущества. Обратился финансовый управляющий для закрытия счёта карты. Мы не можем закрыть счёт, пока не будет погашена указанная комиссия. Должны ли мы аннулировать комиссию или ФУ должен её погасить?",
    "У клиента имеется присуждение по кредиту действующее с 2019 года, деньги взыскивались ФССП. В период действия присуждения у клиента списались д/с напрямую в кредит. Просьба уточнить правомерность списаний и какие риски для банка при отказе клиенту в возврате?",
    "Клиент обратилась с проблемой возврата денежных средств, потраченных на получение повторного свидетельства о праве на наследство. Причина в том, что банк предоставил нотариусу неверную информацию. Имеются ли репутационные риски для банка при отказе клиенту в возмещении?",
    "Просьба дать оценку рисков если мы клиенту откажем в возврате комиссии за подписку. У клиента по подписке не действовала финансовая часть из-за чего не было произведено начисление бонусов. Клиент просит вернуть деньги за подписку за тот период когда она не действовала.",
    "В настоящее время у доверителя имеется иностранный паспорт, перевод отсутствует. Прошу уточнить, обратиться за переводом может только доверитель или доверенное лицо к переводчику?",
    "Обратилась мама несовершеннолетнего 15-летнего ребенка. Уточняет необходимо ли предоставлять доверенность от ребенка на снятие денежных средств по его счету?",
    "В Банк обратился попечитель ограниченно дееспособного клиента по вопросу снятия ограничений, какие требуются документы для снятия этого маркера?",
    'Клиент просит предоставить ответ в соответствие с ФЗ "О рассмотрении обращений граждан и организаций РФ". Просьба дать пояснения что это подразумевает, какие требования.',
    "В банк обратилось доверенное лицо и просит предоставить справку о выплаченном кредите доверителя. Прошу дать заключение о возможности предоставления информации по предоставленной доверенности.",
    "Можно ли предоставить доверенному лицу выписки по счетам доверителя на основании приложенной доверенности?",
    "Прошу сообщить можем ли мы по доверенности предоставить доверенному лицу копию кредитного договора?",
    "Можно ли предоставить информацию (справки по задолженности, выписки по счетам, кредитные договора) по данной доверенности?",
    "Могу ли на основании предоставленной доверенности предоставить информацию наследнику о том, что кредитная карта умершего не была застрахована с определённого периода?",
    "Предоставляет ли право доверенность, предъявленная доверенным лицом, открывать счета на имя доверителя для зачисления социальных пособий?",
]
"""

TEST_REQUESTS = [
    "2602037000392478 просьба проверить возможность выплаты наследства согласно вложенным документам. Спасибо"
]


# --- Заглушка PostgreSQL (патчим там, где используется) ---
@pytest.fixture(autouse=True)
def mock_postgres():
    fake_task = MagicMock()
    fake_task.meta = {"graph": "graph_common"}

    with (
        patch("app.customer_care_agent_pipeline.graph_classify.update_task"),
        patch("app.customer_care_agent_pipeline.graph_ocr.get_task", return_value=fake_task),
        patch("app.customer_care_agent_pipeline.graph_poa.save_error"),
        patch("app.customer_care_agent_pipeline.graph_poa_deprecated.save_error"),
        patch("app.customer_care_agent_pipeline.search_graph.save_error"),
        patch("tools.db_logging.db_repository"),
        patch("tools.performance_analytics.PerformanceAnalytics._save_metric"),
    ):
        yield


# --- Unit-тесты ---
class TestTools:
    def test_get_npa_weight_constitution(self):
        from app.customer_care_agent_pipeline.tools import get_npa_weight
        assert get_npa_weight("конституция российской федерации") == 100

    def test_get_npa_weight_federal_law(self):
        from app.customer_care_agent_pipeline.tools import get_npa_weight
        assert get_npa_weight("федеральный закон о банках") == 97

    def test_get_npa_weight_president_decree(self):
        from app.customer_care_agent_pipeline.tools import get_npa_weight
        assert get_npa_weight("указ президента рф") == 96

    def test_get_npa_weight_government_resolution(self):
        from app.customer_care_agent_pipeline.tools import get_npa_weight
        assert get_npa_weight("постановление правительства рф") == 94

    def test_get_npa_weight_ministry_order(self):
        from app.customer_care_agent_pipeline.tools import get_npa_weight
        assert get_npa_weight("приказ минфина россии") == 92

    def test_get_npa_weight_unknown(self):
        from app.customer_care_agent_pipeline.tools import get_npa_weight
        assert get_npa_weight("неизвестный документ") == 0

    def test_get_judicial_practice_weight_ks(self):
        from app.customer_care_agent_pipeline.tools import get_judicial_practice_weight
        assert get_judicial_practice_weight("постановление конституционного суда рф") == 50
        assert get_judicial_practice_weight("определение конституционного суда рф") == 49

    def test_get_judicial_practice_weight_vs(self):
        from app.customer_care_agent_pipeline.tools import get_judicial_practice_weight
        assert get_judicial_practice_weight("постановление пленума верховного суда рф") == 47
        assert get_judicial_practice_weight("постановление президиума верховного суда рф") == 46

    def test_get_judicial_practice_weight_cassation(self):
        from app.customer_care_agent_pipeline.tools import get_judicial_practice_weight
        assert get_judicial_practice_weight("постановление кассационного суда") == 40

    def test_get_judicial_practice_weight_appeal(self):
        from app.customer_care_agent_pipeline.tools import get_judicial_practice_weight
        assert get_judicial_practice_weight("постановление арбитражного апелляционного суда") == 39

    def test_get_judicial_practice_weight_unknown(self):
        from app.customer_care_agent_pipeline.tools import get_judicial_practice_weight
        assert get_judicial_practice_weight("неизвестный документ") == 0


# --- E2E-тесты (GigaChat + OpenSearch, без PostgreSQL) ---
class TestFullPipeline:
    @pytest.mark.flaky(reruns=2, reruns_delay=5)
    @pytest.mark.parametrize("question", TEST_REQUESTS, ids=[f"q{i}" for i in range(len(TEST_REQUESTS))])
    def test_pipeline_general_query(self, question: str):
        from app.customer_care_agent_pipeline.graph_classify import build_graph
        graph = build_graph()

        inputs = {
            "messages": [HumanMessage(content=question)],
            "message_id": uuid.uuid4(),
            "chat_id": uuid.uuid4(),
            "documents": ["{test_doc}"],
            "task_id": uuid.uuid4(),
        }

        start = time.perf_counter()
        response = graph.invoke(inputs)
        duration = time.perf_counter() - start

        assert "classification_category" in response, "Нет категории классификации"
        assert "final_answer" in response or "answer" in response, "Нет ответа от графа"

        answer = response.get("final_answer") or response.get("answer", "")
        assert answer and len(answer.strip()) > 10, f"Ответ слишком короткий: {answer[:100]}"

        print(f"\nOK | {duration:.1f}s | {response['classification_category']} | {question[:60]}...")


class TestClassification:
    @pytest.mark.parametrize("question,expected_category", [
        ("Можно ли предоставить выписку по доверенности?", "по доверенности"),
        ("Какие права у попечителя?", "по доверенности"),
        ("Что говорит ФЗ о персональных данных?", "общетеоретический"),
        ("Как оспорить решение суда?", "общетеоретический"),
    ])
    @pytest.mark.flaky(reruns=2, reruns_delay=5)
    def test_query_classification(self, question: str, expected_category: str):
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

        assert "classification_category" in response
        assert response["classification_category"] in [
            "общетеоретический", "по доверенности", "смешанный", "иной документ", "иное"
        ], f"Некорректная категория: {response['classification_category']}"

        print(f"\nOK | {question[:50]}... -> {response['classification_category']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
