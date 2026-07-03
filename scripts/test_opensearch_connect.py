"""Проверка подключения к OpenSearch с текущими credentials."""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parent.parent
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT / "src"))

from config.config import settings

settings["OPENSEARCH_SSL"] = os.getenv("OPENSEARCH_SSL", "true").lower() == "true"
settings["OPENSEARCH_SSL_VERIFY_CERT"] = os.getenv("OPENSEARCH_SSL_VERIFY_CERT", "false").lower() == "true"
settings["OPENSEARCH_URL"] = os.getenv("OPENSEARCH_URL")
settings["OPENSEARCH_USER"] = os.getenv("OPENSEARCH_USER")
settings["OPENSEARCH_PASSWORD"] = os.getenv("OPENSEARCH_PASSWORD")
settings["OPENSEARCH_TIMEOUT"] = int(os.getenv("OPENSEARCH_TIMEOUT", "30"))
settings["OPENSEARCH_SSL_CERT_PATH"] = os.getenv("OPENSEARCH_SSL_CERT_PATH")

from infrastructure.opensearch_driver.src.client import get_client

client = get_client()

print(f"URL:  {settings['OPENSEARCH_URL']}")
print(f"User: {settings['OPENSEARCH_USER']}")
print(f"Pass: {'*' * len(settings['OPENSEARCH_PASSWORD'])}")
print()

# 1. Ping
try:
    ok = client.ping()
    print(f"Ping: {'OK' if ok else 'FAIL'}")
except Exception as e:
    print(f"Ping: FAIL — {e}")

# 2. Cluster info
try:
    info = client.info()
    print(f"Cluster: {info.get('cluster_name', '?')} / {info.get('version', {}).get('number', '?')}")
except Exception as e:
    print(f"Cluster info: FAIL — {e}")

# 3. Список индексов
try:
    indices = client.cat.indices(format="json")
    print(f"Indices: {len(indices)} шт.")
    for idx in indices[:10]:
        print(f"  - {idx['index']}  ({idx.get('docs.count', '?')} docs, {idx.get('store.size', '?')})")
    if len(indices) > 10:
        print(f"  ... и ещё {len(indices) - 10}")
except Exception as e:
    print(f"Indices: FAIL — {e}")
