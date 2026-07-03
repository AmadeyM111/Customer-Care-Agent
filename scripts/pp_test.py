import os
import sys
import json
import uuid
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parent.parent
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT / "src"))

from config.config import settings

settings["GIGACHAT_SECRET"] = os.getenv("GIGACHAT_SECRET")
settings["GIGACHAT_EMBEDDER_SECRET"] = os.getenv("GIGACHAT_EMBEDDER_SECRET")
settings["OPENSEARCH_URL"] = os.getenv("OPENSEARCH_URL")
settings["OPENSEARCH_USER"] = os.getenv("OPENSEARCH_USER")
settings["OPENSEARCH_PASSWORD"] = os.getenv("OPENSEARCH_PASSWORD")
settings["GIGACHAT_VERIFY_SSL_CERTS"] = os.getenv("GIGACHAT_VERIFY_SSL_CERTS", "true").lower() == "true"
settings["RUSSIAN_TRUSTED_ROOT_CA_PEM_PATH"] = os.getenv("RUSSIAN_TRUSTED_ROOT_CA_PEM_PATH")
settings["OPENSEARCH_SSL"] = os.getenv("OPENSEARCH_SSL", "true").lower() == "true"
settings["OPENSEARCH_SSL_VERIFY_CERT"] = os.getenv("OPENSEARCH_SSL_VERIFY_CERT", "false").lower() == "true"
settings["GIGACHAT_CERT"] = os.getenv("GIGACHAT_CERT")
settings["GIGACHAT_EMBEDDER_CERT"] = os.getenv("GIGACHAT_EMBEDDER_CERT")
settings["POSTGRES_PASSWORD"] = os.getenv("POSTGRES_PASSWORD")
settings["POSTGRES_HOST"] = os.getenv("POSTGRES_HOST")
settings["POSTGRES_USER"] = os.getenv("POSTGRES_USER")
settings["POSTGRES_PORT"] = os.getenv("POSTGRES_PORT")
settings["POSTGRES_SCHEMA"] = os.getenv("POSTGRES_SCHEMA")
settings["POSTGRES_DB"] = os.getenv("POSTGRES_DB")
settings["LOGLEVEL"] = os.getenv("LOGLEVEL", "INFO")

import time
from unittest.mock import patch

from app.schema.db import TaskSchema
from tools.pipelines_processor import run_ocr_pipeline

# Текст страниц из JSON (вместо OCR)
JSON_PATH = ROOT / "scripts" / "Иной документ.json"
with open(JSON_PATH, "r", encoding="utf-8") as f:
    pages = json.load(f)

print(f"Загружено страниц: {len(pages)}")
for i, p in enumerate(pages):
    print(f"--- Страница {i+1} ({len(p)} символов) ---")
    print(p[:200], "..." if len(p) > 200 else "")

query = "2602037000392478 просьба проверить возможность выплаты наследства согласно вложенным документам. Спасибо"
task_id = uuid.uuid4()

# Мок get_task: возвращаем фейковую задачу с нужным графом
fake_task = TaskSchema(id=task_id, meta={"graph": "graph_check_doc"})


with patch("app.customer_care_agent_pipeline.graph_ocr.get_task", return_value=fake_task):
    t_start = time.perf_counter()
    result = run_ocr_pipeline(query, pages, task_id)
    t_spent = time.perf_counter() - t_start


print("\n=== РЕЗУЛЬТАТ ===")
print(f"Классификация: graph_check_doc (иной документ)")
print(f"Время: {t_spent:.2f}с")
print(f"Ответ:\n{result['answer']}")
print(f"Источники: {result['sources']}")


# Сохраняем отчёт
report = {
    "query": query,
    "classification": "graph_check_doc",
    "pages_count": len(pages),
    "pages_preview": [p[:300] for p in pages],
    "answer": result["answer"],
    "sources": result["sources"],
    "time_seconds": round(t_spent, 2),
    "input_tokens": result["input_tokens"],
    "output_tokens": result["output_tokens"],
}

REPORT_PATH = ROOT / "scripts" / "test_report.json"
with open(REPORT_PATH, "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)

print(f"\nОтчёт сохранён: {REPORT_PATH}")
