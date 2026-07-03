import os
from dynaconf import Dynaconf

settings = Dynaconf(
    environments=True,
    load_dotenv=True,
    envvar_prefix=False,
    settings_files=["./src/config/customer_care_agent_settings.toml"],
)

# Константы для явного импорта в search_graph_v2.py
PRINCIPLES_IDX_NAME = settings.get("PRINCIPLES_IDX_NAME", "authorization_principles")
DOCUMENT_IDX_NAME = settings.get("DOCUMENT_IDX_NAME", "general_law_documents")
SEGMENTS_IDX_NAME = settings.get("SEGMENTS_IDX_NAME", "general_law_segments")
DOCUMENT_IDX_NAME_SHORT = "general_law_document_categories"
SEGMENTS_IDX_NAME_SHORT = "general_law_segment_categories"
