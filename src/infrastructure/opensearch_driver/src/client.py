from config.config import settings
from opensearchpy import OpenSearch


def get_client() -> OpenSearch:
    if settings["OPENSEARCH_SSL"] or settings["OPENSEARCH_SSL_VERIFY_CERT"]:
        return OpenSearch(
            settings["OPENSEARCH_URL"],
            http_auth=(settings["OPENSEARCH_USER"], settings["OPENSEARCH_PASSWORD"]),
            use_ssl=settings["OPENSEARCH_SSL"],
            verify_certs=settings["OPENSEARCH_SSL_VERIFY_CERT"],
            ca_certs=settings.get("OPENSEARCH_SSL_CERT_PATH", None),
            timeout=settings["OPENSEARCH_TIMEOUT"],
        )
    else:
        return OpenSearch(
            settings["OPENSEARCH_URL"],
            http_auth=(settings["OPENSEARCH_USER"], settings["OPENSEARCH_PASSWORD"]),
            timeout=settings["OPENSEARCH_TIMEOUT"],
        )



