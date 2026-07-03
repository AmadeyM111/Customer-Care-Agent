from app.customer_care_agent_pipeline.classification_rules import (
    apply_query_routing_rules,
    classify_attached_pages,
)


POA_KEYWORDS = ["доверенност", "доверенное лицо", "представител", "поверенн"]
DOC_KEYWORDS = ["документ", "вложен", "приложен", "справк", "свидетельств", "заключени"]
ATTENTION_NOTE = "requires document review"


def route(question, documents=None):
    return apply_query_routing_rules(
        question=question,
        documents=documents or [],
        poa_keywords=POA_KEYWORDS,
        doc_keywords=DOC_KEYWORDS,
        default_attention_note=ATTENTION_NOTE,
    )


def test_pz_1052224_stays_poa_for_explicit_power_review():
    category, note = route(
        "Обращается представитель по доверенности. У доверителя блокировка по 115-ФЗ. "
        "Просьба проверить, какие интересы доверителя доверенное лицо может представлять в банке. "
        "Может ли она подавать и подписывать документы с целью снятия ограничений по 115-ФЗ?",
        ["doc"],
    )

    assert category == "по доверенности"
    assert note == ""


def test_pz_1056606_routes_to_general_for_insurance_personal_data_question():
    category, note = route(
        "Просьба проверить и подтвердить факт возможности предоставить клиенту информацию "
        "по условиям договора страхования и кредитного договора доверителя. "
        "Включая предоставление персональной информации доверенному лицу. Доверенность прилагаем.",
        ["doc"],
    )

    assert category == "общеправовой"
    assert note == ATTENTION_NOTE


def test_consent_agreement_routes_to_general_even_if_query_mentions_poa():
    category, note = route(
        "Доверенное лицо предоставляет соглашение, где указана фраза "
        "\"дают согласие на открытие счетов\". Уточните, необходима ли доверенность.",
        ["doc"],
    )

    assert category == "общеправовой"
    assert note == ATTENTION_NOTE


def test_guardianship_query_routes_to_general_without_poa_review():
    category, note = route(
        "Обратился опекун недееспособного клиента банка. Может ли он закрыть счет по предоставленным документам?",
        ["doc"],
    )

    assert category == "общеправовой"
    assert note == ATTENTION_NOTE


def test_attached_consent_is_not_poa_document():
    is_poa, note = classify_attached_pages(
        "Открытие номинальных счетов по соглашению",
        [
            "СОГЛАСИЕ\n"
            "даю согласие на открытие счетов на имя моих детей в ПАО Сбербанк\n"
            "в любых уполномоченных организациях"
        ],
    )

    assert is_poa is False
    assert "согласие" in note.lower()


def test_attached_guardianship_documents_are_not_poa_document():
    is_poa, note = classify_attached_pages(
        "Закрытие счета опекуном",
        ["ПОСТАНОВЛЕНИЕ\nО назначении опекуна совершеннолетнего недееспособного\nРазрешить закрыть счета"],
    )

    assert is_poa is False
    assert "опеке" in note.lower()
