import json
import ssl
import uuid
from typing import Tuple

import httpx
from fastapi import HTTPException
from httpx import HTTPTransport, Response
from httpx_retries import RetryTransport, Retry
from tools.logger import LOGGER as logging

from config.config import settings

from infrastructure.ocr.models import MsgProperties, PredictParams, Request


class OCRProcessor:
    retry_policy = Retry(**settings.OCR_RETRY_POLICY)

    def process_file(self, file_bytes: bytes, corr_id: uuid.UUID) -> str:
        response, work_id = self._sberocr(file_bytes, corr_id)

        if response.status_code not in (200, 201):
            logging.error(f"SberOCR вернул ошибку. {response.content} code: {response.status_code}")
            raise HTTPException(
                status_code=404, detail="Не удалось распознать текст в файле"
            )

        return work_id

    def _sberocr(self, file_bytes: bytes, corr_id: uuid.UUID) -> Tuple[Response, str]:
        work_id = str(corr_id)
        logging.info(f"SberOCR req WorkId: {work_id}")
        params = Request(
            scenarioId=settings["OCR_SCENARIO_ID"],
            predictParams=PredictParams(
                msgProperties=MsgProperties(),
            ),
        ).model_dump_json()
        logging.info(f"SberOCR req params: {params}")
        params_bytes = params.encode("utf-8")

        files = {
            "rq": ("predictParams_async.json", params_bytes),
            "files": ("buffer.pdf", file_bytes),
        }

        with httpx.Client(
            transport=RetryTransport(
                retry=self.retry_policy,
            ),
            verify=self.get_ssl_context()
            if settings["OCR_SSL_CERT"] and settings["OCR_SSL_KEY"]
            else False,
        ) as client:
            response = client.post(
                settings["OCR_URL"],
                files=files,
                headers={
                    "work-id": work_id,
                    "x-scenario": settings["OCR_SCENARIO_ID"],
                },
            )

        return response, work_id

    def get_ssl_context(self) -> ssl.SSLContext:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = settings.get("OCR_CHECK_HOSTNAME", False)
        context.verify_mode = ssl.CERT_NONE

        cert = settings.get("OCR_SSL_CERT")
        key = settings.get("OCR_SSL_KEY")
        if cert and key:
            context.load_cert_chain(certfile=cert, keyfile=key)

        return context


ocr_processor = OCRProcessor()