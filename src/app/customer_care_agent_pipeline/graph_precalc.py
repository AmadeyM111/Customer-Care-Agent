from config.config import settings

# полные названия кодексов
CODE_FULL_NAMES = [name.lower() for name in settings["mapping"].values() if 'кодекс' in name.lower()]
# международные договоры, соглашения, конвенции
INTERNATIONAL_DOC_TYPES = ["договор", "конвенция", "соглашение", "дополнительное соглашение"]
# федеральные законы, кодексы
FEDERAL_LAW_TYPES = ["федеральный закон", "закон рф"] + CODE_FULL_NAMES
# указы, распоряжения Президента РФ
PRESIDENT_KEYWORDS = ["президента"]
# постановления и распоряжения Правительства РФ
GOVERNMENT_KEYWORDS = ["правительства"]
# НПА федеральных органов власти
DEPARTMENT_DOC_TYPES = ["постановление", "приказ", "положение", "решение", "правил", "указан", "инструкц", "письм",
                        "информац"]
DEPARTMENT_BODY_KEYWORDS = [
    "министерств", "агентств", "служб", "минфин", "банк россии", "цбр",
    "департамент", "фонд", "фсб", "фнс", "мвд", "госстандарт"
]

NPA_HIERARCHY_RULES = [
    (lambda name: name.startswith("конституция российской федерации"), 100),
    (lambda name: any(name.startswith(k) for k in INTERNATIONAL_DOC_TYPES) or "европ" in name, 99),
    (lambda name: name.startswith("федеральный конституционный закон"), 98),
    (lambda name: any(name.startswith(k) for k in FEDERAL_LAW_TYPES), 97),
    (lambda name: name.startswith("указ") and any(k in name for k in PRESIDENT_KEYWORDS), 96),
    (lambda name: name.startswith("распоряжение") and any(k in name for k in PRESIDENT_KEYWORDS), 95),
    (lambda name: name.startswith("постановление") and any(k in name for k in GOVERNMENT_KEYWORDS), 94),
    (lambda name: name.startswith("распоряжение") and any(k in name for k in GOVERNMENT_KEYWORDS), 93),
    (lambda name: any(k in name for k in DEPARTMENT_DOC_TYPES) and any(k in name for k in DEPARTMENT_BODY_KEYWORDS), 92)
]

# конституционный суд
KS_KEYWORDS = ["конституционного суда"]
# верховный суд
VS_VAS_KEYWORDS = ["верховного суда", "высшего арбитражного суда"]

# типы актов
DEFINITION_RESOLUTION_TYPES = ["определение", "решение"]
REVIEW_GENERALIZATION_LETTER_TYPES = ["обзор", "обобщение", "письмо"]
DEFINITION_CASSATION_RESOLUTION_TYPES = ["определение", "кассационное определение", "решение"]

# кассационная инстанция
CASSATION_KEYWORDS = ["суда по интеллектуальным правам", "кассационного суда"]
# апелляционная инстанция
APPEAL_KEYWORDS = ["арбитражного апелляционного суда"]

JUDICIAL_HIERARCHY_RULES = [
    # --- Конституционный Суд РФ ---
    (lambda name: name.startswith("постановление") and any(k in name for k in KS_KEYWORDS), 50),
    (lambda name: any(name.startswith(k) for k in DEFINITION_RESOLUTION_TYPES) and any(k in name for k in KS_KEYWORDS),
     49),
    (lambda name: name.startswith("обзор") and any(k in name for k in KS_KEYWORDS), 48),

    # --- Верховный Суд РФ и бывший ВАС РФ ---
    (
        lambda name: name.startswith("постановление") and "пленум" in name and any(k in name for k in VS_VAS_KEYWORDS),
        47),
    (lambda name: name.startswith("постановление") and "президиум" in name and any(k in name for k in VS_VAS_KEYWORDS),
     46),
    (lambda name: any(name.startswith(k) for k in REVIEW_GENERALIZATION_LETTER_TYPES) and "президиум" in name and any(
        k in name for k in VS_VAS_KEYWORDS), 45),
    (lambda name: name.startswith("постановление") and any(k in name for k in VS_VAS_KEYWORDS), 44),
    (lambda name: any(name.startswith(k) for k in DEFINITION_RESOLUTION_TYPES) and any(
        k in name for k in VS_VAS_KEYWORDS), 43),
    (lambda name: name.startswith("обзор") and any(k in name for k in VS_VAS_KEYWORDS), 42),

    # --- Коллегии ---
    (lambda name: any(name.startswith(k) for k in DEFINITION_CASSATION_RESOLUTION_TYPES) and "ск" in name and any(
        k in name for k in VS_VAS_KEYWORDS), 41),

    # --- Нижестоящие суды ---
    (lambda name: name.startswith("постановление") and "округ" in name and "арбитражного суда" in name, 40),
    (lambda name: name.startswith("постановление") and any(k in name for k in CASSATION_KEYWORDS), 40),
    (lambda name: name.startswith("постановление") and any(k in name for k in APPEAL_KEYWORDS), 39),
]
