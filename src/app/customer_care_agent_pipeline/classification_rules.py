from __future__ import annotations


NON_POA_DOC_KEYWORDS = (
    "согласие",
    "соглашени",
    "волеизъявлен",
)

GUARDIANSHIP_KEYWORDS = (
    "опекун",
    "опека",
    "орган опеки",
    "попечител",
    "подопеч",
    "недееспособ",
)

INSURANCE_KEYWORDS = (
    "страхован",
    "страхов",
    "полис",
    "страховщик",
)

GENERAL_LAW_DETAIL_KEYWORDS = (
    "персональн",
    "кредитн договор",
    "договор страхован",
)

EXPLICIT_POA_REVIEW_KEYWORDS = (
    "полномоч",
    "по доверенности",
    "по данной доверенности",
    "проверить доверенность",
    "проверьте доверенность",
    "можем ли по доверенности",
    "можем ли по данной доверенности",
)

NON_POA_GUARDIAN_DOC_KEYWORDS = (
    "постановление",
    "о назначении опекуна",
    "разрешить закрыть счета",
    "подопечн",
    "орган опеки",
)


def _contains_any(text: str, keywords: tuple[str, ...] | list[str]) -> bool:
    return any(keyword in text for keyword in keywords)


def apply_query_routing_rules(
    question: str,
    documents: list[str] | None,
    poa_keywords: list[str],
    doc_keywords: list[str],
    default_attention_note: str,
) -> tuple[str | None, str]:
    question_lower = (question or "").lower()
    has_documents = bool(documents)

    if not question_lower.strip():
        return "общеправовой", default_attention_note

    has_poa = _contains_any(question_lower, tuple(poa_keywords))
    has_doc = _contains_any(question_lower, tuple(doc_keywords))
    has_non_poa_doc_signal = _contains_any(question_lower, NON_POA_DOC_KEYWORDS)
    has_guardianship_signal = _contains_any(question_lower, GUARDIANSHIP_KEYWORDS)
    has_insurance_signal = _contains_any(question_lower, INSURANCE_KEYWORDS)
    has_general_law_detail = _contains_any(question_lower, GENERAL_LAW_DETAIL_KEYWORDS)
    has_explicit_poa_review = _contains_any(question_lower, EXPLICIT_POA_REVIEW_KEYWORDS)

    if has_documents and has_non_poa_doc_signal:
        return "общеправовой", default_attention_note

    if has_guardianship_signal and not has_explicit_poa_review:
        return "общеправовой", default_attention_note

    if has_poa and has_insurance_signal and has_general_law_detail and not has_explicit_poa_review:
        return "общеправовой", default_attention_note

    if has_poa:
        return "по доверенности", ""

    if has_doc and has_documents:
        return "общеправовой", ""

    return None, ""


def classify_attached_pages(question: str, pages: list[str]) -> tuple[bool | None, str]:
    question_lower = (question or "").lower()
    full_text = "\n".join(pages).lower().strip()

    if not full_text:
        return None, ""

    has_formal_poa_marker = (
        "настоящей доверенностью" in full_text
        or "доверенность\n" in full_text
        or "\nдоверенность" in full_text
    )
    has_non_poa_doc_signal = _contains_any(full_text, NON_POA_DOC_KEYWORDS)
    has_guardianship_doc_signal = _contains_any(full_text, NON_POA_GUARDIAN_DOC_KEYWORDS)

    if has_non_poa_doc_signal and not has_formal_poa_marker:
        return False, "Обратите внимание: предоставлен документ 'согласие' или 'соглашение', а не доверенность. Требуется доверенность."

    if has_guardianship_doc_signal and not has_formal_poa_marker:
        return False, "Обратите внимание: приложены документы об опеке или распоряжении органа опеки, а не доверенность."

    if "соглас" in question_lower and has_non_poa_doc_signal and not has_formal_poa_marker:
        return False, "Обратите внимание: предоставлен документ 'согласие', а не доверенность. Требуется доверенность."

    return None, ""
