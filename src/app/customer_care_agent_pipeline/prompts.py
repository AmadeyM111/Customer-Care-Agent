from langchain_core.messages import SystemMessage
from langchain_core.prompts import ChatPromptTemplate, HumanMessagePromptTemplate
from config.config import settings


RAG_PROMPT = ChatPromptTemplate(
    [("system", settings["RAG_PROMPT_SYSTEM"]), ("user", settings["RAG_PROMPT_USER"])]
)

HYDE_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", settings["HYDE_PROMPT_SYSTEM"]),
        (
            "user",
            "{question}",
        ),
    ]
)

REWRITE_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", settings["REWRITE_PROMPT_SYSTEM"]),
        (
            "user",
            "{question}",
        ),
    ]
)


POA_CLASSIFICATION_PROMPT = ChatPromptTemplate(
    [
        ("system", settings["POA_CLASSIFICATION_PROMPT_SYSTEM"]),
        ("user", settings["POA_CLASSIFICATION_PROMPT_USER"]),
    ]
)


POA_POWERS_PROMPT = ChatPromptTemplate.from_messages(
    [
        SystemMessage(content=settings["POA_POWERS_SYSTEM_PROMPT"]),
        HumanMessagePromptTemplate.from_template("{question}"),
    ]
)

CLASSIFICATION_PROMPT = ChatPromptTemplate(
    [
        ("system", settings.classify_prompt.system.strip()),
        ("user", settings.classify_prompt.user),
    ]
)

DECOMPOSE_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", settings["DECOMPOSE_PROMPT_SYSTEM"]),
        (
            "user",
            "{question}"
        ),
    ]
)


MIXED_PROMPT = ChatPromptTemplate(
    [
        ("system", settings["MIXED_FINAL_SYSTEM_PROMPT"]),
        ("user", settings["MIXED_FINAL_USER_PROMPT"])
    ]
)
