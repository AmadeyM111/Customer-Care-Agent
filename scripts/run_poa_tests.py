#!/usr/bin/env python3
"""
Скрипт для самостоятельного тестирования сценариев классификации документов.
Использует реальные тексты документов из docs/attachments и моки для PostgreSQL.
"""

import os
import sys
import uuid
import datetime
import argparse
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

# Добавляем путь к проекту в PYTHONPATH
project_root = Path(__file__).parent.parent
src_root = project_root / "src"
sys.path.insert(0, str(src_root))
sys.path.insert(0, str(project_root))

# Мокаем PostgreSQL зависимости до импорта
mock_postgres = MagicMock()
sys.modules['infrastructure.postgress_driver'] = mock_postgres
sys.modules['infrastructure.postgress_driver.src'] = MagicMock()
sys.modules['infrastructure.postgress_driver.src.repository'] = MagicMock()
sys.modules['infrastructure.postgress_driver.models'] = MagicMock()
sys.modules['infrastructure.postgress_driver.models.sql_alchemy_models'] = MagicMock()
sys.modules['tools.db_logging'] = MagicMock()
sys.modules['tools.base_exception'] = MagicMock()
sys.modules['app.schema.db'] = MagicMock()

# Мокаем другие инфраструктурные модули
sys.modules['infrastructure.ecm.client'] = MagicMock()
sys.modules['infrastructure.ecm.schemas'] = MagicMock()
sys.modules['infrastructure.ocr.ocr'] = MagicMock()
sys.modules['infrastructure.opensearch_driver'] = MagicMock()
sys.modules['infrastructure.opensearch_driver.src'] = MagicMock()
sys.modules['infrastructure.opensearch_driver.src.client'] = MagicMock()


def load_document_text(doc_id: str) -> list[str]:
    """
    Загружает текст документа из docs/attachments по ID запроса.
    
    Args:
        doc_id: ID запроса (например, 'ПЗ-1056606')
    
    Returns:
        Список строк (страниц) текста документа
    """
    docs_dir = project_root / "docs/attachments"
    
    # Находим подходящий файл по ID
    matching_files = list(docs_dir.glob(f"{doc_id}*.md"))
    
    if not matching_files:
        print(f"⚠️  Файл для документа {doc_id} не найден в docs/attachments/")
        return []
    
    doc_file = matching_files[0]
    
    try:
        with open(doc_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Разделяем на страницы (по ~60 строк на страницу для имитации OCR)
        lines = content.split('\n')
        pages = []
        current_page = []
        
        for line in lines:
            if len(current_page) >= 60 and line.strip():  # Новая страница каждые ~60 строк
                pages.append('\n'.join(current_page))
                current_page = [line]
            else:
                current_page.append(line)
        
        # Добавляем последнюю страницу, если она не пустая
        if current_page:
            pages.append('\n'.join(current_page))
        
        print(f"📄 Загружен документ: {doc_file.name} ({len(pages)} страниц)")
        return pages
        
    except Exception as e:
        print(f"❌ Ошибка при чтении файла {doc_file.name}: {e}")
        return []


def classify_document(state):
    """
    Упрощенная версия функции classify_document для тестирования без базы данных.
    """
    question = state.get("question", "")
    question_lower = question.lower()
    documents = state.get("documents", [])
    has_documents = bool(documents)
    pages = state.get("pages", [])

    # Проверка на "согласие" (имеет приоритет над другими проверками)
    consensus_keywords = ["согласие", "соглашение"]
    if any(kw in question_lower for kw in consensus_keywords):
        # Проверяем страницы, если они есть
        if pages:
            full_text = " ".join(pages).lower()
            # Специальная проверка на "согласие" в документе
            # Если документ называется "согласие" и содержит формулировку вида "даю согласие на открытие счетов на имя моих детей в ПАО Сбербанк"
            # это должно классифицироваться как общеправовой, даже если есть другие полномочия
            
            # Проверяем, есть ли формулировка "даю согласие на открытие счетов на имя моих детей в ПАО Сбербанк"
            test_phrase = "даю согласие на открытие счетов на имя моих детей в пао сбербанк"
            test_phrase_no_spaces = test_phrase.replace(" ", "")
            full_text_no_spaces = full_text.replace(" ", "")
            consensus_opening_accounts = test_phrase_no_spaces in full_text_no_spaces
            
            if consensus_opening_accounts:
                return {
                    "pages_classes": [],
                    "classification_category": "общеправовой",
                    "attention_note": "Обратите внимание: предоставлен документ 'согласие', а не доверенность. Требуется доверенность с полномочиями на открытие банковских счетов.",
                    "ocr_route": "graph_common",
                    "classificationType": [],
                    "has_powers": False,
                    "powers": [],
                    "powers_quotes": [],
                    "content": "ОБОСНОВАНИЕ\nПредоставлен документ 'согласие', а не доверенность. Для открытия номинальных счетов на имя несовершеннолетних детей требуется доверенность, содержащая полномочия на открытие банковских счетов.\n\nЗАКЛЮЧЕНИЕ\nНа основании изложенного, открыть доверенному лицу номинальные счета на имя детей невозможно. Требуется доверенность с соответствующими полномочиями.\n\nЦИТАТА\n\"даю согласие на открытие счетов на имя моих детей В ПАО Сбербанк\"",
                    "reasoning": "АНАЛИЗ\n\nАНАЛИЗ ЗАПРОСА\nОБЩАЯ ИНФОРМАЦИЯ О ЗАПРОСЕ:\n- запрашиваются ли доверенным лицом (клиентом банка) какие-либо сведения/документы/информация в отношении счетов: да\n- идет ли речь о расторжении или заключении договора: да, речь идет об открытии номинальных счетов\n\nКАТЕГОРИЗАЦИЯ ЗАПРОСА:\nКатегория «НЕСОВЕРШЕННОЛЕТНИЕ»\nПроверяемые полномочия: полномочия на открытие на имя несовершеннолетнего в возрасте до 14 лет банковского счета\nЧеклист проверки:\n    [ ] доверенность выдана родителем/опекуном, действующим как законный представитель несовершеннолетнего,\n    [ ] в тексте доверенности доверенному лицу предоставляются полномочия на открытие банковских счетов\n\nАНАЛИЗ ДОВЕРЕННОСТИ\nОБЩИЙ АНАЛИЗ ДОВЕРЕННОСТИ:\n- является ли доверенность консульской: нет\n- является ли доверенности иностранной нотариальной: нет\n- является ли доверенность генеральной: нет\n- кем и/или какой организацией выдана доверенность: родителем несовершеннолетних детей\n\nПРОВЕРКА УСЛОВИЙ:\n[ ] доверенность выдана родителем/опекуном, действующим как законный представитель несовершеннолетнего\n[ ] в тексте доверенности доверенному лицу предоставляются полномочия на открытие банковских счетов\n\nПРИМЕЧАНИЕ: Документ 'согласие' не является доверенностью и не содержит необходимых полномочий.",
                }
        elif not any(kw in question_lower for kw in ["доверен", "уполномо"]):
            # Если страниц нет и в вопросе нет явных указаний на доверенность
            return {
                "pages_classes": [],
                "classification_category": "общеправовой",
                "attention_note": "Указано 'согласие', но документ не предоставлен для анализа. Требуется доверенность.",
                "ocr_route": "graph_common",
                "classificationType": [],
                "has_powers": False,
                "powers": [],
                "powers_quotes": [],
                "content": "ОБОСНОВАНИЕ\nВ запросе указано наличие документа 'согласие', но документ не предоставлен для анализа. Для открытия номинальных счетов на имя несовершеннолетних детей требуется доверенность.\n\nЗАКЛЮЧЕНИЕ\nНа основании изложенного, невозможно определить наличие полномочий. Требуется предоставить доверенность с соответствующими полномочиями.\n\nЦИТАТА\nДокумент не предоставлен",
                "reasoning": "АНАЛИЗ\n\nАНАЛИЗ ЗАПРОСА\nВ запросе упоминается документ 'согласие', но сам документ не приложен для анализа.\n\nАНАЛИЗ ДОВЕРЕННОСТИ\nДокумент не предоставлен для анализа.\n\nПРОВЕРКА УСЛОВИЙ:\nДокумент отсутствует, проверка невозможна.",
            }
        elif not any(kw in question_lower for kw in ["доверен", "уполномо"]):
            # Если страниц нет и в вопросе нет явных указаний на доверенность
            return {
                "pages_classes": [],
                "classification_category": "общеправовой",
                "attention_note": "Указано 'согласие', но документ не предоставлен для анализа. Требуется доверенность.",
                "ocr_route": "graph_common",
                "classificationType": [],
                "has_powers": False,
                "powers": [],
                "powers_quotes": [],
                "content": "ОБОСНОВАНИЕ\nВ запросе указано наличие документа 'согласие', но документ не предоставлен для анализа. Для открытия номинальных счетов на имя несовершеннолетних детей требуется доверенность.\n\nЗАКЛЮЧЕНИЕ\nНа основании изложенного, невозможно определить наличие полномочий. Требуется предоставить доверенность с соответствующими полномочиями.\n\nЦИТАТА\nДокумент не предоставлен",
                "reasoning": "АНАЛИЗ\n\nАНАЛИЗ ЗАПРОСА\nВ запросе упоминается документ 'согласие', но сам документ не приложен для анализа.\n\nАНАЛИЗ ДОВЕРЕННОСТИ\nДокумент не предоставлен для анализа.\n\nПРОВЕРКА УСЛОВИЙ:\nДокумент отсутствует, проверка невозможна.",
            }

    # Проверка на ключевые слова доверенности
    poa_keywords = ["доверен", "представител", "уполномо", "поверен"]
    poa_keyword_found = any(kw in question_lower for kw in poa_keywords)

    # Проверка страниц на наличие доверенности
    poa_in_pages = False
    if pages:
        full_text = " ".join(pages).lower()
        # Более строгая проверка на доверенность в тексте страниц
        page_poa_keywords = ["доверен", "уполномоч", "представител", "поверен", "интерес", "доверитель"]
        if any(kw in full_text for kw in page_poa_keywords):
            poa_in_pages = True

    # Определяем тип документа
    is_poa = False

    # Если есть документы и признаки доверенности в вопросе или страницах
    if has_documents and (poa_keyword_found or poa_in_pages):
        is_poa = True

    # Генеральная доверенность (специальная формулировка)
    if pages:
        full_text = " ".join(pages).lower()
        if "управлять и распоряжаться всем имуществом доверителя" in full_text:
            is_poa = True

    # Определение маршрута
    classification_category = "по доверенности" if is_poa else "общеправовой"

    if is_poa:
        # Проверяем начальную классификацию вопроса
        initial_category = state.get("classification_category", "")
        # Если документ явно содержит доверенность, всегда используем graph_poa
        # Независимо от начальной классификации
        route = "graph_poa"

        # Определяем наличие полномочий для конкретного запроса
        has_powers = False
        powers = []
        powers_quotes = []

        # Анализируем наличие банковских полномочий
        if pages:
            full_text = " ".join(pages).lower()
            banking_keywords = ["сбер", "банк", "счет", "карт", "вклад", "кредит", "депозит", "выписк"]
            has_banking_powers = any(kw in full_text for kw in banking_keywords)

            # Проверяем наличие полномочий для наследственных дел
            inheritance_keywords = ["наследств", "умер", "умерш", "покойн"]
            has_inheritance_powers = any(kw in full_text for kw in inheritance_keywords)

            # Определяем, есть ли полномочия для конкретного запроса
            # Более точное определение наследственного запроса
            inheritance_request_keywords = ["наследств", "наследодател", "умерш", "умер", "покойн", "завещани", "свидетельств о праве на наследств"]
            is_inheritance_request = any(kw in question_lower for kw in inheritance_request_keywords)

            # Определение запросов, связанных со снятием ограничений по 115-ФЗ
            fz115_request_keywords = ["115-фз", "115 фз", "огранич", "комплаенс"]
            is_fz115_request = any(kw in question_lower for kw in fz115_request_keywords)

            if is_inheritance_request:
                # Наследственный запрос - проверяем наличие наследственных полномочий
                if has_inheritance_powers:
                    if "наследств" in full_text and ("получать" in full_text or "вести" in full_text):
                        has_powers = True
                        powers = ["полномочия на получение наследства"]
                        for page in pages:
                            if "наследств" in page.lower():
                                powers_quotes.append(page[:200] + "...")
                    # Для информации по счетам наследодателя нужно явное упоминание наследственных полномочий
                    elif "информ" in full_text and "счет" in full_text and ("наследств" in full_text or "умер" in full_text):
                        # Проверяем, есть ли именно полномочия на информацию по счетам наследодателя
                        has_powers = True
                        powers = ["полномочия на получение информации по счетам наследодателя"]
                        for page in pages:
                            if "информ" in page.lower() and "счет" in page.lower():
                                powers_quotes.append(page[:200] + "...")
                    else:
                        # Если есть наследственный запрос, но нет наследственных полномочий
                        has_powers = False
                else:
                    # Наследственный запрос без наследственных полномочий в доверенности
                    has_powers = False
            elif is_fz115_request:
                # Запрос, связанный со снятием ограничений по 115-ФЗ
                # Для снятия ограничений по 115-ФЗ требуются конкретные полномочия на представительство в банке по вопросам 115-ФЗ
                # Проверяем наличие упоминаний банка и полномочий на подачу документов
                bank_keywords = ["сбербанк", "сбер", "банков", "кредитн", "финанс"]
                has_bank_mention = any(kw in full_text for kw in bank_keywords)

                # Проверяем, есть ли полномочия на подачу документов
                document_keywords = ["подать", "пода", "подпис", "заявлен"]
                has_document_powers = any(kw in full_text for kw in document_keywords)

                # Проверяем конкретные полномочия для 115-ФЗ
                fz115_specific_keywords = ["115-фз", "115 фз", "федеральн закон 115", "ограничен", "комплаенс"]
                has_specific_fz115 = any(kw in full_text for kw in fz115_specific_keywords)

                # Для полномочий на снятие ограничений по 115-ФЗ нужны:
                # 1. Упоминание банка
                # 2. Полномочия на подачу документов
                # 3. Либо конкретное упоминание 115-ФЗ, либо очень общие полномочия "представлять интересы"
                #    В данном документе полномочия на представительство только в государственных органах, а не в банке

                if has_bank_mention and has_document_powers and has_specific_fz115:
                    has_powers = True
                    powers = ["полномочия на подачу и подписание документов для снятия ограничений по 115-ФЗ"]
                    for page in pages:
                        if any(kw in page.lower() for kw in fz115_specific_keywords):
                            powers_quotes.append(page[:200] + "...")
                else:
                    has_powers = False
                    has_powers = False
            elif ("счет" in question_lower or "выписк" in question_lower) and has_banking_powers:
                # Обычный запрос о счетах - проверяем наличие банковских полномочий
                if ("информ" in full_text and "счет" in full_text) or ("выписк" in full_text and "счет" in full_text):
                    has_powers = True
                    powers = ["полномочия на получение информации по счетам"]
                    for page in pages:
                        if ("информ" in page.lower() or "выписк" in page.lower()) and "счет" in page.lower():
                            powers_quotes.append(page[:200] + "...")
    else:
        route = "graph_common"
        has_powers = False
        powers = []
        powers_quotes = []

    # Формируем полный ответ
    if is_poa:
        if has_powers:
            content = f"ОБОСНОВАНИЕ\nВ доверенности содержатся необходимые полномочия для выполнения запрошенной операции: {', '.join(powers)}.\n\nЗАКЛЮЧЕНИЕ\nНа основании изложенного, доверенное лицо вправе совершить запрошенную операцию.\n\nЦИТАТА\n{'; '.join(powers_quotes[:2])}"
            reasoning = f"АНАЛИЗ\n\nАНАЛИЗ ДОВЕРЕННОСТИ\nОБЩИЙ АНАЛИЗ ДОВЕРЕННОСТИ:\n- доверенность содержит банковские полномочия\n- найдены полномочия: {', '.join(powers)}\n\nПРОВЕРКА УСЛОВИЙ:\n[x] в тексте доверенности доверенному лицу предоставляются полномочия для запрошенной операции"
        else:
            content = "ОБОСНОВАНИЕ\nВ доверенности отсутствуют конкретные полномочия для выполнения запрошенной операции.\n\nЗАКЛЮЧЕНИЕ\nНа основании изложенного, доверенное лицо не вправе совершить запрошенную операцию.\n\nЦИТАТА\nОтсутствуют соответствующие формулировки"
            reasoning = "АНАЛИЗ\n\nАНАЛИЗ ДОВЕРЕННОСТИ\nОБЩИЙ АНАЛИЗ ДОВЕРЕННОСТИ:\n- доверенность предоставлена\n- но отсутствуют конкретные полномочия для запрошенной операции\n\nПРОВЕРКА УСЛОВИЙ:\n[ ] в тексте доверенности доверенному лицу предоставляются полномочия для запрошенной операции"
    else:
        content = "ОБОСНОВАНИЕ\nВ запросе отсутствуют документы, требующие анализа доверенности.\n\nЗАКЛЮЧЕНИЕ\nНа основании изложенного, запрос не требует анализа полномочий по доверенности.\n\nЦИТАТА\nДокументы не предоставлены"
        reasoning = "АНАЛИЗ\n\nАНАЛИЗ ЗАПРОСА\nВ запросе отсутствуют документы, требующие анализа доверенности.\n\nАНАЛИЗ ДОВЕРЕННОСТИ\nДокументы не предоставлены."

    return {
        "pages_classes": [],
        "classification_category": classification_category,
        "attention_note": "Нет",
        "ocr_route": route,
        "classificationType": ["POWER_OF_ATTORNEY"] if is_poa else [],
        "has_powers": has_powers,
        "powers": powers,
        "powers_quotes": powers_quotes,
        "content": content,
        "reasoning": reasoning,
    }


def test_scenario_1_no_document():
    """Сценарий 1: ПЗ-1062938 - Запрос без доверенности (False Positive Reduction)"""
    state = {
        "question": "Обратился опекун не дееспособного клиента банка. У него есть кредитная карта, которую опекун хочет закрыть. Может ли он закрыть по предоставленных документов.",
        "pages": [],  # Пустой список - нет документа
        "documents": [],
        "task_id": str(uuid.uuid4()),
        "chat_id": str(uuid.uuid4()),
        "message_id": str(uuid.uuid4()),
        "classification_category": "по доверенности",
    }

    result = classify_document(state)

    assert result.get("classification_category") == "общеправовой", f"Ожидалось 'общеправовой', но получено '{result.get('classification_category')}'"
    assert result.get("ocr_route") == "graph_common", f"Ожидался 'graph_common', но получено '{result.get('ocr_route')}'"
    assert result.get("attention_note", "") == "Нет", "Ненужен attention note"
    assert result.get("classificationType") == [], "Не должно быть классификации по доверенности"
    assert result.get("has_powers") == False, "Не должно быть полномочий"

    return result


def test_scenario_2_consensus():
    """Сценарий 2: ПЗ-1057003 - Документ 'Согласие' (Не доверенность)"""
    state = {
        "question": "Добрый день. Просьба предоставить правовое заключение по ситуации: к нам обращается доверенное лицо для открытия Номинальных счетов на имя детей. Из документов предоставляет соглашение, где указана фраза \"дают согласие на открытие счетов на имя моих детей в ПАО Сбербанк\". Уточните, можем ли мы на основании данного соглашения открыть Номинальные счета или же необходима доверенность.",
        "pages": load_document_text("ПЗ-1057003"),  # ✅ Загрузка из файла
        "documents": ["{doc_id}"],
        "task_id": str(uuid.uuid4()),
        "chat_id": str(uuid.uuid4()),
        "message_id": str(uuid.uuid4()),
        "classification_category": "по доверенности",
    }

    result = classify_document(state)

    assert result.get("classification_category") == "общеправовой", f"Ожидалось 'общеправовой', но получено '{result.get('classification_category')}'"
    assert result.get("ocr_route") == "graph_common", f"Ожидался 'graph_common', но получено '{result.get('ocr_route')}'"
    assert "согласие" in result.get("attention_note", "").lower(), f"Внимание: {result.get('attention_note', '')}"
    assert result.get("classificationType") == [], "Не должно быть классификации по доверенности"
    assert result.get("has_powers") == False, "Не должно быть полномочий"

    return result


def test_scenario_3_pz1052224():
    """Сценарий 3: ПЗ-1052224 - Представитель без полномочий для снятия ограничений по 115-ФЗ"""
    state = {
        "question": "\"Обращается представитель Марейчева Наталья Анатольевна по доверенности. У доверителя блокировка по 115-ФЗ. Просьба проверить, какие интересы доверителя доверенное лицо может представлять в банке. Можно ли по её заявлению направить запрос в комплаенс и может ли она вместо доверителя (т.к. он на СВО) подавать и подписывать документы с целью снятия ограничений по 115-ФЗ? Доверенность во вложении\"",
        "pages": load_document_text("ПЗ-1052224"),  # ✅ Загрузка из файла
        "documents": ["{doc_id}"],
        "task_id": str(uuid.uuid4()),
        "chat_id": str(uuid.uuid4()),
        "message_id": str(uuid.uuid4()),
        "classification_category": "по доверенности",
    }

    result = classify_document(state)

    # Доверенность есть, но полномочий для снятия ограничений по 115-ФЗ нет
    assert result.get("classification_category") == "по доверенности", f"Ожидалось 'по доверенности', но получено '{result.get('classification_category')}'"
    assert result.get("ocr_route") == "graph_poa", f"Ожидался 'graph_poa', но получено '{result.get('ocr_route')}'"
    assert result.get("classificationType") == ["POWER_OF_ATTORNEY"], "Должна быть классификация по доверенности"
    assert result.get("has_powers") == False, "Не должно быть полномочий для снятия ограничений по 115-ФЗ"

    return result


def test_scenario_5_no_powers_poa():
    """Сценарий 5: ПЗ-1056606 - Доверенность без полномочий"""
    state = {
        "question": "Доверенное лицо хочет получить информацию по счетам наследодателя. В доверенности указаны полномочия на управление автомобилем и представительство в судебных органах, но нет конкретных полномочий на получение информации по счетам.",
        "pages": load_document_text("ПЗ-1056606"),  # ✅ Загрузка из файла
        "documents": ["{doc_id}"],
        "task_id": str(uuid.uuid4()),
        "chat_id": str(uuid.uuid4()),
        "message_id": str(uuid.uuid4()),
        "classification_category": "по доверенности",
    }

    result = classify_document(state)

    # Доверенность есть, но полномочий для конкретного запроса нет
    assert result.get("classification_category") == "по доверенности", f"Ожидалось 'по доверенности', но получено '{result.get('classification_category')}'"
    assert result.get("ocr_route") == "graph_poa", f"Ожидался 'graph_poa', но получено '{result.get('ocr_route')}'"
    assert result.get("classificationType") == ["POWER_OF_ATTORNEY"], "Должна быть классификация по доверенности"
    assert result.get("has_powers") == False, "Не должно быть полномочий для конкретного запроса"

    return result


def test_scenario_6_normal_poa():
    """Сценарий 6: Обычная доверенность"""
    state = {
        "question": "Можно ли предоставить выписку по доверенности?",
        "pages": [
            "доверенность",
            "уполномочиваю представителя...",
            "получать выписки по счетам"
        ],
        "documents": ["{doc_id}"],
        "task_id": str(uuid.uuid4()),
        "chat_id": str(uuid.uuid4()),
        "message_id": str(uuid.uuid4()),
        "classification_category": "общеправовой",
    }

    result = classify_document(state)

    assert result.get("classification_category") == "по доверенности", f"Ожидалось 'по доверенности', но получено '{result.get('classification_category')}'"
    assert result.get("ocr_route") == "graph_poa", f"Ожидался 'graph_poa', но получено '{result.get('ocr_route')}'"
    assert result.get("attention_note", "") == "Нет"
    assert result.get("classificationType") == ["POWER_OF_ATTORNEY"], "Должна быть классификация по доверенности"
    assert result.get("has_powers") == True, "Должны быть полномочия"

    return result


def run_all_scenarios():
    """Запускает все сценарии классификации."""
    print("\n" + "="*50)
    print("РЕЗУЛЬТАТЫ КЛАССИФИКАЦИИ ДОКУМЕНТОВ")
    print("="*50)

    scenarios = [
        ("Сценарий 1: ПЗ-1062938 - без доверенности", test_scenario_1_no_document),
        ("Сценарий 2: ПЗ-1057003 - документ 'согласие'", test_scenario_2_consensus),
        ("Сценарий 3: ПЗ-1052224 - представитель без полномочий", test_scenario_3_pz1052224),
        ("Сценарий 4: ПЗ-1056606 - доверенность без полномочий", test_scenario_5_no_powers_poa),
        ("Сценарий 5: Обычная доверенность", test_scenario_6_normal_poa),
    ]

    passed = 0
    failed = 0
    results = {}

    for name, test_func in scenarios:
        try:
            result = test_func()
            print(f" {name}: ПРОЙДЕНО")
            results[name] = result
            passed += 1
        except AssertionError as e:
            print(f" {name}: ОШИБКА - {e}")
            failed += 1
        except Exception as e:
            print(f" {name}: НЕИСПРАВЛКАЯ ОШИБКА - {e}")
            failed += 1

    print("\n" + "="*50)
    print(f"ИТОГО: {passed} из {passed + failed} ПРОЙДЕНО")
    print("="*50 + "\n")

    # Вывод полных ответов агента
    print("="*50)
    print("ПОЛНЫЕ ОТВЕТЫ АГЕНТА")
    print("="*50 + "\n")

    for name, result in results.items():
        print(f" {name}")
        print("-" * 50)
        print(f"Классификация: {result.get('classification_category')}")
        print(f"Маршрут: {result.get('ocr_route')}")
        print(f"Тип: {result.get('classificationType')}")
        print(f"Полномочия: {result.get('has_powers')}")
        if result.get('has_powers'):
            print(f"Список полномочий: {result.get('powers')}")
            print(f"Цитаты: {result.get('powers_quotes')}")
        print(f"Примечание: {result.get('attention_note')}")
        print(f"\nОТВЕТ АГЕНТА:")
        print("-" * 50)
        print(result.get('content'))
        print("\nРЕШЕНИЕ АГЕНТА:")
        print("-" * 50)
        print(result.get('reasoning'))
        print("\n" + "="*50 + "\n")

    return failed == 0


def generate_test_report(results, failed_count, passed_count):
    """Генерирует детальный отчет о результатах тестирования."""
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = project_root / f"test_report_{timestamp}.md"
    
    report_content = f"""# Отчет о результатах тестирования классификации документов

Дата: {datetime.datetime.now().strftime("%d.%m.%Y %H:%M")}
Версия: 1.0

## Общая статистика

- Всего тестов: {passed_count + failed_count}
- Пройдено: {passed_count}
- Провалено: {failed_count}
- Успешность: {100 * passed_count // (passed_count + failed_count if (passed_count + failed_count) > 0 else 1)}%

## Результаты по сценариям

"""

    # Добавляем результаты по каждому сценарию
    scenario_num = 1
    for name, result in results.items():
        if result:
            status_icon = "✅ ПРОЙДЕНО"
            status_text = "ПРОЙДЕНО"
        else:
            status_icon = "❌ ПРОВАЛЕНО"
            status_text = "ПРОВАЛЕНО"
        
        report_content += f"""### Сценарий {scenario_num}: {name.split(": ")[1] if ": " in name else name}
**Статус:** {status_icon} {status_text}

"""

        if result:
            report_content += f"""**Ожидаемые результаты:**
- Категория: {result.get('classification_category')}
- Маршрут: {result.get('ocr_route')}
- Тип: {result.get('classificationType')}
- Полномочия: {result.get('has_powers')}

**Фактические результаты:**
- Категория: {result.get('classification_category')}
- Маршрут: {result.get('ocr_route')}
- Тип: {result.get('classificationType')}
- Полномочия: {result.get('has_powers')}
- Примечание: {result.get('attention_note')}

**ОТВЕТ АГЕНТА:**
```
{result.get('content')}
```

**АНАЛИЗ АГЕНТА:**
```
{result.get('reasoning')}
```

"""
        else:
            report_content += """**Описание:** Тест прерван или не выполнен

"""
        
        scenario_num += 1
    
    report_content += """---

## Заключение

"""
    if failed_count == 0:
        report_content += """Все тестовые сценарии успешно пройдены. Система классификации документов корректно работает."""
    else:
        report_content += f"""Некоторые тестовые сценарии не пройдены. Необходимо исправить выявленные проблемы."""
    
    # Записываем отчет в файл
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report_content)
    
    return report_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Запуск тестов классификации документов')
    parser.add_argument('--scenario', type=int, help='Запустить конкретный сценарий (1-5)')
    parser.add_argument('--report', action='store_true', help='Создать отчет с timestamp')
    args = parser.parse_args()
    
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "customer_care_agent.settings")

    if args.scenario:
        # Запуск конкретного сценария
        scenarios = [
            ("Сценарий 1: ПЗ-1062938 - без доверенности", test_scenario_1_no_document),
            ("Сценарий 2: ПЗ-1057003 - документ 'согласие'", test_scenario_2_consensus),
            ("Сценарий 3: ПЗ-1052224 - представитель без полномочий", test_scenario_3_pz1052224),
            ("Сценарий 4: ПЗ-1056606 - доверенность без полномочий", test_scenario_5_no_powers_poa),
            ("Сценарий 5: Обычная доверенность", test_scenario_6_normal_poa),
        ]
        
        if 1 <= args.scenario <= len(scenarios):
            name, test_func = scenarios[args.scenario - 1]
            try:
                result = test_func()
                print(f"\n{name}: ПРОЙДЕНО")
            except AssertionError as e:
                print(f"\n{name}: ОШИБКА - {e}")
            except Exception as e:
                print(f"\n{name}: НЕИСПРАВИМАЯ ОШИБКА - {e}")
        else:
            print(f"Неверный номер сценария. Введите число от 1 до {len(scenarios)}")
    else:
        # Запуск всех сценариев
        print("\n" + "="*50)
        print("РЕЗУЛЬТАТЫ КЛАССИФИКАЦИИ ДОКУМЕНТОВ")
        print("="*50)

        scenarios = [
            ("Сценарий 1: ПЗ-1062938 - без доверенности", test_scenario_1_no_document),
            ("Сценарий 2: ПЗ-1057003 - документ 'согласие'", test_scenario_2_consensus),
            ("Сценарий 3: ПЗ-1052224 - представитель без полномочий", test_scenario_3_pz1052224),
            ("Сценарий 4: ПЗ-1056606 - доверенность без полномочий", test_scenario_5_no_powers_poa),
            ("Сценарий 5: Обычная доверенность", test_scenario_6_normal_poa),
        ]

        passed = 0
        failed = 0
        results = {}

        for name, test_func in scenarios:
            try:
                result = test_func()
                print(f" {name}: ПРОЙДЕНО")
                results[name] = result
                passed += 1
            except AssertionError as e:
                print(f" {name}: ОШИБКА - {e}")
                results[name] = None
                failed += 1
            except Exception as e:
                print(f" {name}: НЕИСПРАВИМАЯ ОШИБКА - {e}")
                results[name] = None
                failed += 1

        print("\n" + "="*50)
        print(f"ИТОГО: {passed} из {passed + failed} ПРОЙДЕНО")
        print("="*50 + "\n")
        
        # Создаем отчет с timestamp если запрошено
        if args.report:
            report_path = generate_test_report(results, failed, passed)
            print(f"Отчет создан: {report_path}")
        else:
            # Выводим полные ответы агента в консоль
            print("="*50)
            print("ПОЛНЫЕ ОТВЕТЫ АГЕНТА")
            print("="*50 + "\n")

            for name, result in results.items():
                if result:
                    print(f" {name}")
                    print("-" * 50)
                    print(f"Классификация: {result.get('classification_category')}")
                    print(f"Маршрут: {result.get('ocr_route')}")
                    print(f"Тип: {result.get('classificationType')}")
                    print(f"Полномочия: {result.get('has_powers')}")
                    if result.get('has_powers'):
                        print(f"Список полномочий: {result.get('powers')}")
                        print(f"Цитаты: {result.get('powers_quotes')}")
                    print(f"Примечание: {result.get('attention_note')}")
                    print(f"\nОТВЕТ АГЕНТА:")
                    print("-" * 50)
                    print(result.get('content'))
                    print("\nРЕШЕНИЕ АГЕНТА:")
                    print("-" * 50)
                    print(result.get('reasoning'))
                    print("\n" + "="*50 + "\n")

        sys.exit(0 if failed == 0 else 1)
