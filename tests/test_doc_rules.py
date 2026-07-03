"""Тесты алгоритма обработки категории 'иной документ'."""
import sys
import os
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from app.customer_care_agent_pipeline.graph_classify import _apply_doc_rules
from config.config import settings


class TestApplyDocRules:

    # Шаг 1: упоминается доверенность - по доверенности

    def test_doverennost_with_docs(self):
        category, note = _apply_doc_rules("Проверьте доверенность клиента", ["doc_id_1"])
        assert category == "по доверенности"
        assert note == ""

    def test_doverennost_without_docs(self):
        category, note = _apply_doc_rules("Обратился с доверенностью для корректировки ПД", [])
        assert category == "по доверенности"
        assert note == ""

    def test_doverennoe_lico(self):
        category, note = _apply_doc_rules("Обратилось доверенное лицо для получения информации", [])
        assert category == "по доверенности"
        assert note == ""

    def test_doverennogo_lica(self):
        category, note = _apply_doc_rules("Запрос от доверенного лица клиента", ["doc1"])
        assert category == "по доверенности"
        assert note == ""

    def test_case_insensitive(self):
        category, note = _apply_doc_rules("ДОВЕРЕННОСТЬ на получение средств", [])
        assert category == "по доверенности"
        assert note == ""

    # Шаг 2: упоминаются документы/вложения + есть вложения - check_doc

    def test_document_with_attachments(self):
        category, note = _apply_doc_rules("Проверьте приложенный документ", ["doc_id_1"])
        assert category == "check_doc"
        assert note == ""

    def test_vlozheniya_with_attachments(self):
        category, note = _apply_doc_rules("Документы во вложении", ["doc_id_1"])
        assert category == "check_doc"
        assert note == ""

    def test_document_without_attachments(self):
        category, note = _apply_doc_rules("Проверьте документ клиента", [])
        assert category == "общеправовой"
        assert note != ""

    # Шаг 3: нет ключевых слов - общеправовой + дисклеймер

    def test_no_keywords_no_docs(self):
        category, note = _apply_doc_rules("Вопрос по блокировке карты клиента", [])
        assert category == "общеправовой"
        assert note != ""

    def test_no_keywords_with_docs(self):
        category, note = _apply_doc_rules("Уточните информацию по клиенту", ["doc_id_1"])
        assert category == "общеправовой"
        assert note != ""

    # Приоритет: доверенность важнее документов

    def test_priority_poa_over_doc(self):
        category, note = _apply_doc_rules("Проверьте доверенность, документы во вложении", ["doc1"])
        assert category == "по доверенности"
        assert note == ""

    def test_empty_question(self):
        category, note = _apply_doc_rules("", [])
        assert category == "общеправовой"
        assert note != ""

    def test_partial_keyword_match(self):
        for word in ["доверенности", "доверенностью", "доверенность"]:
            category, _ = _apply_doc_rules(f"Вопрос по {word}", [])
            assert category == "по доверенности", f"Не сработало для: {word}"


class TestKeywords:

    def test_poa_keywords(self):
        phrases = [
            "проверьте доверенность",
            "по доверенности",
            "доверенностью клиента",
            "доверенное лицо обратилось",
            "запрос от доверенного лица",
            "доверенному лицу",
        ]
        for phrase in phrases:
            has_poa = any(kw in phrase.lower() for kw in settings["POA_KEYWORDS"])
            assert has_poa, f"Не найдено совпадение: '{phrase}'"

    def test_doc_keywords(self):
        phrases = [
            "документ во вложении",
            "документы приложены",
            "вложения прилагаются",
            "файл во вложении",
        ]
        for phrase in phrases:
            has_doc = any(kw in phrase.lower() for kw in settings["DOC_KEYWORDS"])
            assert has_doc, f"Не найдено совпадение: '{phrase}'"
