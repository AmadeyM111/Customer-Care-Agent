from app.customer_care_agent_pipeline.classification_rules import classify_attached_pages


POA_TEXTS = {
    "normal_poa": [
        "ДОВЕРЕННОСТЬ",
        "настоящей доверенностью уполномочиваю представителя",
        "получать выписки по счетам",
    ],
    "general_poa": [
        "ДОВЕРЕННОСТЬ",
        "управлять и распоряжаться всем имуществом доверителя, в чем бы оно ни заключалось и где бы ни находилось",
        "получать наследство",
    ],
    "consent": [
        "СОГЛАСИЕ",
        "даю согласие на открытие счетов на имя моих детей В ПАО Сбербанк",
    ],
}


def test_consent_text_is_not_classified_as_poa_document():
    is_poa, note = classify_attached_pages(
        "Проверка доверенности с документом 'согласие'",
        POA_TEXTS["consent"],
    )

    assert is_poa is False
    assert "согласие" in note.lower()


def test_poa_text_has_no_non_poa_override():
    is_poa, note = classify_attached_pages(
        "Проверка доверенности",
        POA_TEXTS["normal_poa"],
    )

    assert is_poa is None
    assert note == ""
