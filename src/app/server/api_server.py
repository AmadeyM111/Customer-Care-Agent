from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import Lifespan, Send

from fastapi import Request, status
from fastapi.responses import JSONResponse

from app.server.kafka_broker import kafka_broker
from tools.logger import LOGGER as logging, apply_file_config, get_root_logger
from config.config import settings
from app.routes.utils import router as health_router
from app.routes.ocr import router as ocr_router


apply_file_config()
logging = get_root_logger()


class CheckEncodingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Send) -> None | JSONResponse:
        content_type = request.headers.get("content-type")
        if content_type is not None:
            # Если кодировка есть, но это не utf-8
            if "charset=" in content_type.lower() and "charset=utf-8" not in content_type.lower():
                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content="Запросы принимаются только в кодировке utf-8",
                )

        response = await call_next(request)

        return response

@asynccontextmanager
async def customer_care_agent_api_lifespan(_app: FastAPI) -> AsyncIterator[Any]:
    logging.info("starting customer-care-agent service")

    await kafka_broker.connect()

    yield
    logging.info("stopping customer-care-agent service")


def get_customer_care_agent_api(lifespan: Lifespan) -> FastAPI:
    root_path = "" if settings["LOCAL_DEV"] else "/customer-care-agent"
    enable_swagger = settings["ENABLE_SWAGGER"]

    # Если ENABLE_SWAGGER установлена в true, включаем документацию, иначе отключаем
    docs_url = "/docs" if enable_swagger else None
    redoc_url = "/redoc" if enable_swagger else None

    _app = FastAPI(
        title="Customer Care Agent",
        version=settings["CUSTOMER_CARE_AGENT_API_VERSION"],
        root_path=root_path,
        lifespan=lifespan,
        docs_url=docs_url,  # Управляем доступностью Swagger UI через переменную окружения
        redoc_url=redoc_url,
        logger=logging,
    )

    _app.include_router(health_router, prefix="", tags=["health"])
    _app.include_router(ocr_router, prefix="", tags=["ocr"])

    _app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    #_app.add_middleware(CheckEncodingMiddleware)

    return _app

customer_care_agent_api = get_customer_care_agent_api(customer_care_agent_api_lifespan)
