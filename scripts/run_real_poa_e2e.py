#!/usr/bin/env python3
"""
Real E2E checks for POA/document-routing regression cases.

The script uses:
- docs/attachments/*.md as OCR text input;
- .env for GigaChat and OpenSearch credentials;
- real graph_poa for POA cases;
- real graph_common for non-POA routes unless --skip-general-generation is set.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))


@dataclass(frozen=True)
class E2ECase:
    case_id: str
    question: str
    expected_route: Literal["graph_poa", "graph_common"]
    expected_positive: bool | None = None


CASES: tuple[E2ECase, ...] = (
    E2ECase(
        case_id="ПЗ-1052224",
        question=(
            "Обращается представитель Марейчева Наталья Анатольевна по доверенности. "
            "У доверителя блокировка по 115-ФЗ. Просьба проверить, какие интересы "
            "доверителя доверенное лицо может представлять в банке. Можем ли по её "
            "заявлению направить запрос в комплаенс и может ли она вместо доверителя "
            "подавать и подписывать документы с целью снятия ограничений по 115-ФЗ? "
            "Доверенность во вложении"
        ),
        expected_route="graph_poa",
        expected_positive=True,
    ),
    E2ECase(
        case_id="ПЗ-1056606",
        question=(
            "Коллеги, добрый день. Просьба проверить и подтвердить факт возможности "
            "предоставить клиенту информацию по условиям договора страхования и "
            "кредитного договора доверителя. Включая предоставления персональной "
            "информации доверенному лицу. Доверенность прилагаем."
        ),
        expected_route="graph_common",
    ),
    E2ECase(
        case_id="ПЗ-1057003",
        question=(
            "Добрый день. Просьба предоставить правовое заключение по ситуации: к нам "
            "обращается доверенное лицо Екатерина Александровна Р. для открытия "
            "Номинальных счетов на имя детей. Из документов предоставляет соглашение, "
            "где указана фраза \"дают согласие на открытие счетов на имя моих детей "
            "в ПАО Сбербанк\". Уточните, можем ли мы на основании данного соглашения "
            "открыть Номинальные счета или же необходима доверенность. Если доверенность, "
            "то какие конкретно должны быть указаны полномочия. Документы во вложении."
        ),
        expected_route="graph_common",
    ),
    E2ECase(
        case_id="ПЗ-1062938",
        question=(
            "Добрый день. Обратился опекун не дееспособного клиента банка. У него есть "
            "кредитная карта, которую опекун хочет закрыть. Может ли он закрыть по "
            "предоставленных документов."
        ),
        expected_route="graph_common",
    ),
)


POSITIVE_MARKERS = (
    "возможно",
    "достаточ",
    "имеет право",
    "полномочия есть",
)
NEGATIVE_MARKERS = (
    "не содержит необходимых полномочий",
    "отсутствуют полномочия",
    "полномочия отсутствуют",
)


def now_timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def apply_env() -> None:
    load_dotenv(ROOT / ".env")

    from config.config import settings

    for key, value in os.environ.items():
        if key.startswith(("GIGACHAT_", "OPENSEARCH_")) and value:
            settings[key] = value

    bool_keys = (
        "OPENSEARCH_SSL",
        "OPENSEARCH_SSL_VERIFY_CERT",
        "GIGACHAT_VERIFY_SSL_CERTS",
        "GIGACHAT_EMBEDDER_VERIFY_SSL_CERTS",
    )
    for key in bool_keys:
        value = os.getenv(key)
        if value is not None:
            settings[key] = value.lower() == "true"

    if os.getenv("OPENSEARCH_TIMEOUT"):
        settings["OPENSEARCH_TIMEOUT"] = int(os.environ["OPENSEARCH_TIMEOUT"])


def load_pages(case_id: str, page_lines: int = 80) -> list[str]:
    matches = sorted((ROOT / "docs/attachments").glob(f"{case_id}*.md"))
    if not matches:
        raise FileNotFoundError(f"No attachment found for {case_id}")

    lines = matches[0].read_text(encoding="utf-8").splitlines()
    return ["\n".join(lines[i : i + page_lines]) for i in range(0, len(lines), page_lines)]


def resolve_route(question: str, pages: list[str]) -> tuple[str, str]:
    from app.customer_care_agent_pipeline.classification_rules import (
        apply_query_routing_rules,
        classify_attached_pages,
    )
    from config.config import settings

    routed_category, attention_note = apply_query_routing_rules(
        question=question,
        documents=["doc"],
        poa_keywords=settings["POA_KEYWORDS"],
        doc_keywords=settings.get("DOC_KEYWORDS", []),
        default_attention_note=settings.get("OTHER_DOC_ATTENTION_NOTE", ""),
    )

    if routed_category == "общеправовой":
        return "graph_common", attention_note

    page_override, page_note = classify_attached_pages(question, pages)
    if page_override is False:
        return "graph_common", page_note

    return "graph_poa", attention_note


def run_poa(case: E2ECase, pages: list[str]) -> dict:
    from app.customer_care_agent_pipeline.graph_poa import graph_poa

    return graph_poa.invoke(
        {
            "question": case.question,
            "pages": pages,
            "documents": ["doc"],
            "task_id": uuid.uuid4(),
            "chat_id": uuid.uuid4(),
            "message_id": uuid.uuid4(),
            "classification_category": "по доверенности",
        }
    )


def run_common(case: E2ECase, pages: list[str], attention_note: str) -> dict:
    from app.customer_care_agent_pipeline.graph_common import graph_common

    return graph_common.invoke(
        {
            "question": case.question,
            "pages": pages,
            "documents": ["doc"],
            "task_id": uuid.uuid4(),
            "chat_id": uuid.uuid4(),
            "message_id": uuid.uuid4(),
            "classification_category": "общеправовой",
            "attention_note": attention_note,
        }
    )


def assert_poa_answer(case: E2ECase, result: dict) -> None:
    answer = result.get("final_answer", "")
    answer_lower = answer.lower()
    has_positive = any(marker in answer_lower for marker in POSITIVE_MARKERS)
    has_negative = any(marker in answer_lower for marker in NEGATIVE_MARKERS)

    if case.expected_positive is True and (not has_positive or has_negative):
        raise AssertionError(
            f"{case.case_id}: expected positive POA answer, got: {answer[:700]}"
        )

    if case.expected_positive is False and (has_positive or not has_negative):
        raise AssertionError(
            f"{case.case_id}: expected negative POA answer, got: {answer[:700]}"
        )


def write_reports(report_dir: Path, timestamp: str, report: dict) -> tuple[Path, Path]:
    report_dir.mkdir(parents=True, exist_ok=True)
    json_path = report_dir / f"poa_e2e_{timestamp}.json"
    md_path = report_dir / f"poa_e2e_{timestamp}.md"

    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )

    lines = [
        "# POA E2E Report",
        "",
        f"- Timestamp: `{report['timestamp']}`",
        f"- Status: `{report['status']}`",
        f"- Skip general generation: `{report['skip_general_generation']}`",
        "",
    ]

    for item in report["cases"]:
        lines.extend(
            [
                f"## {item['case_id']}",
                "",
                f"- Status: `{item['status']}`",
                f"- Route: `{item.get('route')}`",
                f"- Expected route: `{item['expected_route']}`",
                f"- Expected positive: `{item.get('expected_positive')}`",
                f"- Duration seconds: `{item.get('duration_seconds')}`",
                "",
                "### Question",
                "",
                item["question"],
                "",
            ]
        )

        if item.get("powers") is not None:
            lines.extend(
                [
                    "### Powers",
                    "",
                    "```json",
                    json.dumps(item["powers"], ensure_ascii=False, indent=2, default=str),
                    "```",
                    "",
                ]
            )

        if item.get("error"):
            lines.extend(["### Error", "", str(item["error"]), ""])

        if item.get("answer") is not None:
            lines.extend(["### Full Answer", "", item["answer"], ""])

        if item.get("reasoning"):
            lines.extend(["### Reasoning", "", item["reasoning"], ""])

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-general-generation",
        action="store_true",
        help="Only assert graph_common route for non-POA cases without invoking graph_common.",
    )
    parser.add_argument(
        "--report-dir",
        default="reports",
        help="Directory for timestamped JSON/Markdown reports.",
    )
    args = parser.parse_args()

    apply_env()

    timestamp = now_timestamp()
    report = {
        "timestamp": timestamp,
        "status": "passed",
        "skip_general_generation": args.skip_general_generation,
        "cases": [],
    }

    failures: list[str] = []
    for case in CASES:
        print(f"\n=== {case.case_id} ===")
        case_started = datetime.now()
        case_report = {
            "case_id": case.case_id,
            "question": case.question,
            "expected_route": case.expected_route,
            "expected_positive": case.expected_positive,
            "status": "passed",
            "route": None,
            "answer": None,
            "reasoning": None,
            "powers": None,
            "error": None,
            "duration_seconds": None,
        }
        try:
            pages = load_pages(case.case_id)
            route, attention_note = resolve_route(case.question, pages)
            case_report["route"] = route
            print(f"route={route}, expected={case.expected_route}")

            if route != case.expected_route:
                raise AssertionError(f"expected route {case.expected_route}, got {route}")

            if route == "graph_poa":
                result = run_poa(case, pages)
                assert_poa_answer(case, result)
                case_report["answer"] = result.get("final_answer", "")
                case_report["reasoning"] = result.get("reasoning", "")
                case_report["powers"] = result.get("powers")
                print(f"powers={result.get('powers')}")
                print(f"answer={result.get('final_answer', '')[:500].replace(chr(10), ' ')}")
            elif not args.skip_general_generation:
                result = run_common(case, pages, attention_note)
                final_answer = result.get("final_answer", "")
                if not final_answer.strip():
                    raise AssertionError("graph_common returned empty final_answer")
                case_report["answer"] = final_answer
                case_report["reasoning"] = result.get("reasoning", "")
                print(f"answer={final_answer[:500].replace(chr(10), ' ')}")
            else:
                case_report["answer"] = "graph_common generation skipped"
                print("graph_common generation skipped")

            print("OK")
        except Exception as exc:
            case_report["status"] = "failed"
            case_report["error"] = str(exc)
            failures.append(f"{case.case_id}: {exc}")
            print(f"FAIL: {exc}")
        finally:
            case_report["duration_seconds"] = round(
                (datetime.now() - case_started).total_seconds(),
                3,
            )
            report["cases"].append(case_report)

    if failures:
        report["status"] = "failed"
        print("\nFAILED CASES:")
        for failure in failures:
            print(f"- {failure}")
        json_path, md_path = write_reports(Path(args.report_dir), timestamp, report)
        print(f"\nReport JSON: {json_path}")
        print(f"Report MD:   {md_path}")
        return 1

    json_path, md_path = write_reports(Path(args.report_dir), timestamp, report)
    print("\nALL CASES PASSED")
    print(f"Report JSON: {json_path}")
    print(f"Report MD:   {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
