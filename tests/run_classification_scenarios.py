

import json
import sys
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

# корень customer-care-agent (родитель каталога tests)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC))

# Dynaconf ожидает относительные пути от cwd
import os
from unittest.mock import MagicMock, patch

# Заглушки инфраструктуры до импортов app.* (локальный запуск без OpenSearch и т.д.)
_m = MagicMock()
for _name in (
    "infrastructure.opensearch_driver",
    "infrastructure.opensearch_driver.src",
    "infrastructure.opensearch_driver.src.client",
    "infrastructure.ecm",
    "infrastructure.ecm.client",
    "infrastructure.ecm.schemas",
    "infrastructure.ocr",
    "infrastructure.ocr.ocr",
    "infrastructure.ocr.models",
    "infrastructure.postgress_driver",
    "infrastructure.postgress_driver.src",
    "infrastructure.postgress_driver.src.repository",
    "infrastructure.postgress_driver.models",
    "infrastructure.postgress_driver.models.sql_alchemy_models",
    "tools.db_logging",
):
    sys.modules.setdefault(_name, _m)


def main() -> int:
    data_path = Path(__file__).resolve().parent / "classification_scenarios.json"
    with open(data_path, encoding="utf-8") as f:
        data = json.load(f)

    fixtures: dict[str, str] = data["fixtures"]
    cases: list[dict] = data["cases"]

    from langchain_core.messages import HumanMessage

    from app.customer_care_agent_pipeline.graph_classify import classify_query
    from app.customer_care_agent_pipeline.graph_ocr import classify_document, poa_validation
    from config.config import settings

    fake_task = MagicMock()
    fake_task.meta = {"graph": "auto"}

    def fake_classify_pages(state):
        n = max(1, len(state.get("pages") or [""]))
        return {"pages_classes": ["1"] * n}

    errors: list[str] = []

    with patch("app.customer_care_agent_pipeline.graph_classify.update_task"), patch(
        "app.customer_care_agent_pipeline.graph_ocr.get_task", return_value=fake_task
    ):
        for case in cases:
            cid = case["id"]
            desc = case["description"]
            question = case["question"]
            documents = list(case.get("documents") or [])
            exp = case["expected"]

            print(f"CASE #{cid}: {desc}")
            
            state = {
                "messages": [HumanMessage(content=question)],
                "documents": documents,
                "task_id": uuid.uuid4(),
            }

            out = classify_query(state)
            cat = out.get("classification_category")
            note = out.get("attention_note") or ""
            
            print(f"  -> Classify: {cat}")
            if note:
                print(f"  -> Note: {note[:100]}...")

            case_errors = []
            if cat != exp["classification"]:
                case_errors.append(
                    f"classification: ожидалось {exp['classification']!r}, получено {cat!r}"
                )

            sub = exp.get("attention_note_contains")
            if sub:
                if sub.lower() not in note.lower():
                    case_errors.append(
                        f"attention_note: нет подстроки {sub!r}"
                    )

            # --- poa_validation ---
            if exp.get("answer_contains") and not documents and cat == "по доверенности":
                pv = poa_validation({**state, **out})
                fa = (pv.get("final_answer") or "").lower()
                ac = exp["answer_contains"].lower()
                print(f"  -> Validation Answer: {fa[:100]}...")
                if ac not in fa:
                    case_errors.append(
                        f"poa_validation final_answer: нет {exp['answer_contains']!r}"
                    )
                if exp.get("ocr_route") == "END" and not pv.get("end"):
                    case_errors.append(f"poa_validation: ожидалось end=True")

            # --- classify_document ---
            pf = case.get("pages_fixture")
            if pf and documents:
                pages_text = fixtures[pf]
                pages = [pages_text]
                doc_state = {
                    **state,
                    **out,
                    "pages": pages,
                    "documents": documents,
                }
                with patch("app.customer_care_agent_pipeline.graph_ocr.classify_pages", side_effect=fake_classify_pages):
                    doc_out = classify_document(doc_state)

                route = doc_out.get("ocr_route")
                print(f"  -> OCR Route: {route}")
                
                er = exp.get("ocr_route")
                if er is not None and route != er:
                    case_errors.append(
                        f"ocr_route: ожидалось {er!r}, получено {route!r}"
                    )

                ac = exp.get("answer_contains")
                if ac:
                    fa = (doc_out.get("final_answer") or "").lower()
                    print(f"  -> Final Answer: {fa[:100]}...")
                    if ac.lower() not in fa:
                        case_errors.append(
                            f"classify_document final_answer: нет {ac!r}"
                        )

            if case_errors:
                print(f"  [FAIL] {case_errors}")
                errors.extend([f"#{cid} {e}" for e in case_errors])
            else:
                print("  [PASS]")
            print("-" * 20)


    if errors:
        print("Проверка: FAIL\n")
        for e in errors:
            print(" -", e)
        return 1

    print(f"Проверка: OK ({len(cases)} сценариев, датасет {data_path.name})")
    print(f"POA_NO_DOC (фрагмент): {settings.get('POA_NO_DOC', '')[:60]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
