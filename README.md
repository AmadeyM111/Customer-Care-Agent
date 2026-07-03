# Customer Care Agent

![Customer Care Agent architecture](docs/architecture-overview.svg)

AI-агент для клиентской поддержки по юридическим вопросам. Сервис классифицирует обращения, обрабатывает доверенности и другие вложения через OCR, выполняет поиск по нормативной базе и возвращает ответ через Kafka или REST API.

## Возможности

- маршрутизация общеправовых вопросов и запросов по доверенностям;
- OCR-пайплайн для приложенных документов;
- гибридный поиск в OpenSearch: BM25, векторный поиск, HyDE и реранкинг;
- интеграция с GigaChat, Kafka, PostgreSQL, ECM и Langfuse;
- REST API на FastAPI и асинхронная обработка событий через FastStream;
- миграции базы данных на Alembic.

## Архитектура

```text
src/
├── app/
│   ├── customer_care_agent_pipeline/  # графы, правила, поиск и постобработка
│   ├── routes/                         # REST endpoints
│   ├── schema/                         # API- и event-модели
│   └── server/                         # FastAPI и Kafka entrypoints
├── config/                             # Dynaconf и логирование
├── infrastructure/                     # ECM, OCR, OpenSearch, PostgreSQL
└── tools/                              # задачи, метрики и служебные функции
```

Стартовая иллюстрация выше отражает основные контуры системы. Исходная схема пайплайна находится в [`Architecture/Pipeline_Agent-Customer-Care.drawio`](Architecture/Pipeline_Agent-Customer-Care.drawio).

## Требования

- Python 3.12.3+
- Poetry 2.x
- PostgreSQL
- Kafka
- OpenSearch
- доступ к LLM, OCR и ECM в используемом окружении

## Быстрый старт

```bash
poetry install
cp .env.example .env
poetry run uvicorn src.app.server.api_server:customer_care_agent_api \
  --host 0.0.0.0 \
  --port 8891
```

Swagger UI доступен по адресу `http://localhost:8891/docs`, если `ENABLE_SWAGGER=true`.

Kafka-воркер запускается отдельно:

```bash
PYTHONPATH=src poetry run faststream run \
  src.app.server.faststream_kafka_server:app \
  --workers 1
```

## Конфигурация

Настройки загружаются Dynaconf из:

1. `src/config/customer_care_agent_settings.toml`;
2. переменных окружения;
3. локального `.env`;
4. Vault, если установлен `VAULT_ENABLED_FOR_DYNACONF=true`.

Скопируйте [`.env.example`](.env.example) и заполните только параметры своего окружения. Секреты, приватные ключи и рабочий `.env` не должны попадать в Git.

## Проверки

```bash
poetry run pytest
poetry check
```

Интеграционные сценарии требуют доступности внешних сервисов и запускаются явно:

```bash
poetry run pytest -m integration -o addopts=
```

## Контейнеризация

```bash
docker build \
  -f ci_cd/docker/customer-care-agent.Dockerfile \
  -t customer-care-agent:local \
  .
```

Для локального оркестрирования используйте `ci_cd/docker/customer-care-agent.local.yml` после настройки `.env` и зависимых сервисов.

## Безопасность

- не коммитьте `.env`, токены, пароли, клиентские сертификаты и приватные ключи;
- перед публикацией проверяйте историю репозитория, а не только текущий снимок;
- если секрет когда-либо попадал в Git, удаление файла не отменяет компрометацию — секрет необходимо отозвать и заменить.
