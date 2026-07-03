# Тесты Customer Care Agent

##  Обзор

Этот каталог содержит тесты пайплайна Customer Care Agent.

##  Быстрый старт

### Запуск всех тестов
```bash
cd /path/to/customer-care-agent
poetry run pytest tests/test_pipeline.py -v
```

### Запуск только unit-тестов (рекомендуется для разработки)
```bash
poetry run pytest tests/test_pipeline.py::TestTools -v
```

### Запуск интеграционных тестов (только из корпоративной сети)
```bash
poetry run pytest tests/test_pipeline.py::TestFullPipeline -v
```

##  Структура файлов

```
tests/
├── conftest.py           # Конфигурация pytest
├── test_pipeline.py      # Основные тесты пайплайна
└── README.md             # Эта документация
```

## Типы тестов

### Unit-тесты (`TestTools`)
- **Время выполнения:** < 3 секунд
- **Зависимости:** Не требуют внешних API
- **Статус:** Работают локально

Тестируют:
- Функции ранжирования документов (`get_npa_weight`, `get_judicial_practice_weight`)
- Веса НПА (Конституция, ФЗ, указы, постановления)
- Веса судебной практики (КС, ВС, кассация, апелляция)

### Integration-тесты (`TestFullPipeline`, `TestClassification`)
- **Время выполнения:** 30-60 секунд на тест
- **Зависимости:** Требуют доступа к корпоративному контуру
- **Статус:** Только из сети Сбера

Требуют доступа к:
- GigaChat API (Сбер)
- OpenSearch
- ECM (система управления документами)

##  Покрытие тестами

| Компонент | Статус тестов | Примечание |
|-----------|--------------|------------|
| Утилиты (`tools.py`) | ✅ 11 тестов | Полное покрытие |
| Классификация запросов | ⚠️ Integration | Требует GigaChat API |
| Поиск и ранжирование | ⚠️ Integration | Требует OpenSearch |
| OCR пайплайн | ⚠️ Integration | Требует ECM + OCR API |
| Генерация ответов | ⚠️ Integration | Требует GigaChat API |

##  Настройка окружения

### Для разработки (локальные тесты)
```bash
# Активировать виртуальное окружение
poetry shell

# Запустить unit-тесты
poetry run pytest tests/test_pipeline.py::TestTools -v
```

### Для интеграционных тестов
```bash
# Требуется подключение к корпоративной сети Сбера
# VPN или офисная сеть

poetry run pytest tests/test_pipeline.py::TestFullPipeline -v
```

##  Добавление новых тестов

### Unit-тест (рекомендуется)
```python
def test_my_function():
    """Описание теста."""
    from app.customer_care_agent_pipeline.tools import my_function
    assert my_function(input) == expected_output
```

### Integration-тест
```python
def test_pipeline_with_api():
    """Тест с использованием внешних API."""
    # Настроить credentials
    settings["GIGACHAT_SECRET"] = "..."
    
    from app.customer_care_agent_pipeline.graph_classify import build_graph
    graph = build_graph()
    
    response = graph.invoke(inputs)
    assert response["final_answer"]
```

##  Известные ограничения

### Проблемы с мокированием LLM
Из-за архитектуры проекта (инициализация LLM при импорте модулей), 
unit-тесты для графа LangChain сложно изолировать. 

**Рекомендации:**
1. Использовать unit-тесты для чистых функций (`tools.py`)
2. Integration-тесты запускать только в корпоративной сети
3. Для локальной разработки использовать `TestTools`

### Архитектурные улучшения (на будущее)
Для упрощения тестирования рекомендуется:
1. **Lazy initialization** — создавать LLM при первом использовании
2. **Dependency injection** — передавать зависимости через параметры
3. **Abstract interfaces** — интерфейсы для лёгкого мокирования

##  Устранение неполадок

### Ошибка `KeyError: 'GIGACHAT_SECRET does not exist'`
**Решение:** Настройки устанавливаются после импортов. Убедитесь, что 
`settings[...]` устанавливаются в начале файла, ДО всех импортов из `app.*`.

### Ошибка подключения к GigaChat
**Решение:** Запустите тесты из корпоративной сети Сбера или используйте 
только unit-тесты (`TestTools`).

### Ошибка SSL/OpenSearch
**Решение:** Проверьте настройки SSL в `settings`:
```python
settings["OPENSEARCH_SSL"] = True
settings["OPENSEARCH_SSL_VERIFY_CERT"] = False
```

## Контакты

По вопросам тестирования обращайтесь к:
- Алексей Касикин (автор пайплайна)
- Антон Суриков (автор тестов)
