# infrastructure/ecm/client.py
import uuid
import json
from typing import List

import httpx
from requests_toolbelt.multipart import decoder
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
)

from infrastructure.ecm.schemas import (
    ECMRetrieveRequest,
    ECMResponseMeta,
    ECMDownloadedFile,
)
from config.config import settings
from tools.logger import LOGGER as logging


class ECMClient:
    """
    Клиент к микросервису ECM retrieve-contents-multipart.
    Поддерживает http, https, CA path, и отключение проверки TLS.
    """

    def __init__(
        self,
        base_url: str,
        user: str,
        client_name: str,
        object_store: str | None = None,
        ca_cert_path: str | None = None,  # путь к CA bundle
        verify: bool = True,  # отключить TLS верификацию
    ):
        self.base_url = base_url
        self.user = user
        self.client_name = client_name
        self.object_store = object_store

        self.ca_cert_path = ca_cert_path
        self.verify = verify

    def _get_httpx_client_kwargs(self) -> dict:
        """
        Возвращает параметры для httpx.Client с учётом https/http,
        CA bundle и режима disable_verify.
        """
        kwargs: dict = {}
        is_https = self.base_url.lower().startswith("https://")

        if not is_https:
            return kwargs  # http → ничего не настраиваем

        # 1) disable_verify=True → отключаем проверку
        if not self.verify:
            kwargs["verify"] = False
            return kwargs

        # 2) если указан путь к CA → используем его
        if self.ca_cert_path:
            kwargs["verify"] = self.ca_cert_path
            return kwargs

        # 3) иначе → стандартная верификация httpx
        # (ничего не ставим — будет verify=True)
        return kwargs

    @retry(
        stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    def retrieve_files(
        self,
        request_model: ECMRetrieveRequest,
    ) -> List[ECMDownloadedFile]:
        headers = {
            "Content-Type": "application/json",
            "user": self.user,
            "client": self.client_name,
            "id": f"{{{uuid.uuid4()}}}",
        }
        if self.object_store:
            headers["objectStore"] = self.object_store

        body = {
            "documents": [
                {
                    "id": d.id,
                    "withSign": d.with_sign,
                    "attributes": d.attributes,
                }
                for d in request_model.documents
            ]
        }

        logging.debug(f"ECM request: {headers} {body}")

        client_kwargs = self._get_httpx_client_kwargs()
        logging.debug(f"ECM httpx client kwargs: {client_kwargs}")

        with httpx.Client(**client_kwargs) as client:
            response = client.post(self.base_url, headers=headers, json=body)

        logging.info(f"ECM response: {response.status_code}")

        if response.status_code >= 400:
            raise RuntimeError(f"ECM error {response.status_code}: {response.text}")

        content_type = response.headers.get("Content-Type")
        multipart = decoder.MultipartDecoder(response.content, content_type)

        files_by_name: dict[str, bytes] = {}
        metadata_raw: dict | None = None

        for part in multipart.parts:
            cd = part.headers.get(b"Content-Disposition", b"").decode("utf-8")

            if 'name="files"' in cd:
                filename = self._get_header_value(cd, "filename")
                if filename:
                    files_by_name[filename] = part.content

            elif 'name="response"' in cd:
                metadata_raw = json.loads(part.content.decode("utf-8"))

        if metadata_raw is None:
            raise RuntimeError(
                "В multipart-ответе ECM не найдена JSON-часть 'response'"
            )

        meta = ECMResponseMeta.model_validate(metadata_raw)

        result: List[ECMDownloadedFile] = []

        for doc_meta in meta.documents:
            if doc_meta.fileName not in files_by_name:
                raise RuntimeError(
                    f"В multipart-ответе ECM нет файла с fileName={doc_meta.fileName} "
                    f"для документа id={doc_meta.id}"
                )

            result.append(
                ECMDownloadedFile(
                    document_id=doc_meta.id,
                    file_name=doc_meta.fileName,
                    content=files_by_name[doc_meta.fileName],
                    content_type=doc_meta.contentType,
                )
            )

        return result

    @staticmethod
    def _get_header_value(header: str, key: str) -> str | None:
        for piece in header.split(";"):
            piece = piece.strip()
            if piece.startswith(key + "="):
                return piece.split("=", 1)[1].strip('"')
        return None


# Инициализация клиента
ecm_client = ECMClient(
    base_url=settings.ECM_BASE_URL,
    user=settings.ECM_USER,
    client_name=settings.ECM_CLIENT_NAME,
    object_store=settings.ECM_OBJECT_STORE,
    ca_cert_path=settings.get("ECM_CERT_PATH", None),
    verify=settings.get("ECM_SSL_VERIFY", True),
)
