from langchain_gigachat import GigaChat, GigaChatEmbeddings

from config.config import settings
from infrastructure.opensearch_driver.src.client import get_client

llm = GigaChat(
    base_url=settings.get('GIGACHAT_URL', None),
    model=settings["GIGACHAT_MODEL_NAME"],
    credentials=settings.get("GIGACHAT_SECRET", None),
    cert_file=settings.get("GIGACHAT_AUTH_CERT", None),
    key_file=settings.get("GIGACHAT_AUTH_KEY", None),
    scope=settings["GIGACHAT_SCOPE"],
    verify_ssl_certs=settings.get("GIGACHAT_VERIFY_SSL_CERTS", True),
    ca_bundle_file=str(settings["GIGACHAT_CERT"])
    if settings.get("GIGACHAT_VERIFY_SSL_CERTS", True) and settings.get("GIGACHAT_CERT")
    else None,
    temperature=settings["LLM_PARAMS"]["temperature"],
    top_p=settings["LLM_PARAMS"]["top_p"],
    repetition_penalty=settings["LLM_PARAMS"]["repetition_penalty"],
    profanity_check=settings["LLM_PARAMS"]["profanity_check"],
    timeout=settings["LLM_PARAMS"]["timeout"],
)

llm_classificator = GigaChat(
    base_url=settings.get('GIGACHAT_URL', None),
    model=settings["GIGACHAT_MODEL_NAME"],
    credentials=settings.get("GIGACHAT_SECRET", None),
    cert_file=settings.get("GIGACHAT_AUTH_CERT", None),
    key_file=settings.get("GIGACHAT_AUTH_KEY", None),
    scope=settings["GIGACHAT_SCOPE"],
    verify_ssl_certs=settings.get("GIGACHAT_VERIFY_SSL_CERTS", True),
    ca_bundle_file=str(settings["GIGACHAT_CERT"])
    if settings.get("GIGACHAT_VERIFY_SSL_CERTS", True) and settings.get("GIGACHAT_CERT")
    else None,
    temperature=settings["CLASSIFICATOR_LLM_PARAMS"]["temperature"],
    top_p=settings["CLASSIFICATOR_LLM_PARAMS"]["top_p"],
    repetition_penalty=settings["CLASSIFICATOR_LLM_PARAMS"]["repetition_penalty"],
    profanity_check=settings["CLASSIFICATOR_LLM_PARAMS"]["profanity_check"],
    timeout=settings["CLASSIFICATOR_LLM_PARAMS"]["timeout"],
    max_tokens=settings["CLASSIFICATOR_LLM_PARAMS"]["max_tokens"],
)

embeddings = GigaChatEmbeddings(
    base_url=settings.get('GIGACHAT_EMBEDDER_URL', None),
    model=settings["GIGACHAT_EMBEDDER_MODEL"],
    credentials=settings.get('GIGACHAT_EMBEDDER_SECRET', None),
    cert_file=settings.get("GIGACHAT_EMBEDDER_AUTH_CERT", None),
    key_file=settings.get("GIGACHAT_EMBEDDER_AUTH_KEY", None),
    scope=settings["GIGACHAT_EMBEDDER_SCOPE"],
    verify_ssl_certs=settings.get("GIGACHAT_EMBEDDER_VERIFY_SSL_CERTS", True),
    ca_bundle_file=str(settings["GIGACHAT_EMBEDDER_CERT"])
    if settings.get("GIGACHAT_EMBEDDER_VERIFY_SSL_CERTS", True) and settings.get("GIGACHAT_EMBEDDER_CERT")
    else None,
)

search_client = get_client()

