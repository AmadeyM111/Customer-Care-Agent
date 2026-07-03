import traceback
import uuid
from pathlib import Path

import anyio
from fastapi import (
    APIRouter,
    HTTPException,
    Response,
    status,
    Request,
    Depends,
    BackgroundTasks,
)
from fastapi.responses import StreamingResponse
from starlette.datastructures import FormData

from app.schema.db import TaskSchema
from app.schema.message import OutputMessage, InputMessage
from app.server.faststream_kafka_server import send_answer
from config.config import settings
from infrastructure.ecm.client import ecm_client
from infrastructure.ecm.schemas import ECMDownloadedFile, ECMRetrieveRequest
from infrastructure.ocr.models import OCRResultInfo, ResultModelOCR, OCRResultResponse
from infrastructure.ocr.ocr import ocr_processor
from tools.db_logging import save_error
from tools.logger import LOGGER as logging
from tools.pipelines_processor import run_ocr_pipeline
from tools.tasks import get_task

router = APIRouter()


async def big_form(request: Request) -> FormData:
    logging.debug("Got ocr results")
    return await request.form(max_part_size=50 * 1024 * 1024)


def def_process_ocr_answer(
    info: OCRResultInfo, files: ResultModelOCR, task: TaskSchema
):
    try:
        logging.info("Getting input query")
        query = task.in_message.get_query()

        logging.info("Parsing OCR texts")
        pages = [page.text for page in files.pages]

        logging.info("Starting ocr pipeline")
        pipeline_result = run_ocr_pipeline(query, pages, task.id, user_id=task.in_message.user_id)

        logging.info("Preparing Out message")
        out_mess = OutputMessage(
            user_id=task.in_message.user_id,
            chat_id=task.in_message.chat_id,
            message_id=task.in_message.message_id,
            enquiry_id=task.in_message.enquiry_id,
            content=pipeline_result["answer"],
            reasoning=pipeline_result.get("reasoning"),
            sources=[],
            error=None,
        )

        logging.info("Sending answer")
        anyio.from_thread.run(send_answer, out_mess)
    except Exception as exc:
        logging.error(f"Got error processing ocr answer: {exc}")
        error_info = {
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "info": info.model_dump(mode="json"),
            "files": files.model_dump(mode="json"),
        }
        save_error(error_info, task_id=task.id)
        send_error_answer(
            f"Error processing ocr answer, work_id: {info.workId} == task_id",
        )


def send_error_answer(exception_text: str, in_mess: InputMessage):
    logging.info("Preparing Out error message")
    out_mess = OutputMessage(
        user_id=in_mess.user_id,
        chat_id=in_mess.chat_id,
        message_id=in_mess.message_id,
        content="",
        sources=[],
        error=exception_text,
        enquiry_id=in_mess.enquiry_id,
    )
    logging.info("Sending error answer")
    anyio.from_thread.run(send_answer, out_mess)


def process_exception(exc: Exception, in_mess: InputMessage, exception_text: str):
    error_info = {
        "error": str(exc),
        "traceback": traceback.format_exc(),
    }
    save_error(error_info, in_mess.chat_id, in_mess.message_id)

    send_error_answer(exception_text, in_mess)


@router.post(
    path="/results",
    status_code=status.HTTP_200_OK,
    name="Результаты распознавания ML LB",
    description="Результаты распознавания ML LB",
)
def ocr(
    background_tasks: BackgroundTasks,
    form: FormData = Depends(big_form),
) -> OCRResultResponse:
    # Если извлечение текста не удалось, все равно возвращаем 200 об успешном получении
    logging.info("Got ocr results")
    logging.debug(f"Form data: {form}")

    info = form["info"]
    files = form["files"]

    logging.info("Got ocr results form fields")
    logging.debug(f"Info data: {info}")
    logging.debug(f"Files data: {files}")

    try:
        valid_info = OCRResultInfo.model_validate_json(info)
        logging.info(f"Successfully validated info for workId: {valid_info.workId}")
        task = get_task(valid_info.workId)
        in_mess = task.in_message
        logging.info("Got input message")
    except Exception as e:
        logging.error(f"Error validating info: {e}\n{traceback.format_exc()}")
        raise

    try:
        valid_files = ResultModelOCR.model_validate_json(files)
        logging.info(
            f"Successfully validated files, got {len(valid_files.pages)} pages"
        )
    except Exception as e:
        logging.error(f"Error validating files: {e}\n{traceback.format_exc()}")
        process_exception(
            exc=e, in_mess=in_mess, exception_text="Error validating OCR files"
        )
        raise

    logging.info("Checking OCR results is success")
    if not valid_info.isSuccessful:
        logging.info("OCR isSuccessful = False. Sending response.")
        process_exception(
            exc=Exception("OCR isSuccessful = False."),
            in_mess=in_mess,
            exception_text="OCR isSuccessful = False",
        )

        return OCRResultResponse(
            workId=valid_info.workId,
            isSuccess=False,
        )

    if valid_files.pages:
        logging.info(
            f"Starting task for workId: {valid_info.workId} with {len(valid_files.pages)} pages"
        )
        background_tasks.add_task(
            def_process_ocr_answer, info=valid_info, files=valid_files, task=task
        )
    else:
        logging.info(f"No pages found for workId: {valid_info.workId}. Skipping task.")
        process_exception(
            exc=Exception(
                f"No pages found for workId: {valid_info.workId}. Skipping task."
            ),
            in_mess=in_mess,
            exception_text=f"No pages found for workId: {valid_info.workId}. Skipping task.",
        )

    return OCRResultResponse(
        workId=valid_info.workId,
        isSuccess=True,
    )


@router.post(
    path="/send",
    status_code=status.HTTP_200_OK,
    name="Отправка файла из локальной папки в OCR",
    description="Читает файл из test_docs и отправляет в OCR",
)
def ocr_send(filename: str) -> str:
    # Полный путь к файлу
    logging.info(f"ocr send: {filename}")
    file_path = Path(settings["TEST_DOCS_DIR"]) / filename

    logging.info(f"Searching for file: {file_path}")

    # Проверка существования
    if not file_path.exists():
        raise HTTPException(
            status_code=404, detail=f"Файл {filename} не найден в test_docs"
        )

    # Читаем файл в память как bytes
    try:
        file_bytes = file_path.read_bytes()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка чтения файла: {e}")

    # Отправляем в OCR
    work_id = ocr_processor.process_file(
        file_bytes=file_bytes,
        corr_id=uuid.uuid4(),
    )

    logging.info(f"ocr send: {work_id}")
    return work_id


@router.post(
    path="/download",
    status_code=200,
    name="Скачивание файла из ECM",
)
def download(documents: ECMRetrieveRequest):
    logging.info(f"download: {documents}")
    files = ecm_client.retrieve_files(documents)
    files_names = [file.file_name for file in files]
    logging.info(f"download: {files_names}")
    if not files:
        return Response(status_code=404, content="File not found")

    file = files[0]  # ECMDownloadedFile

    return StreamingResponse(
        iter([file.content]),
        media_type=file.content_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{file.file_name}"'},
    )


@router.post(
    path="/download/to/ocr",
    status_code=status.HTTP_200_OK,
    name="Скачивание файла из ECM и отправка в OCR",
    description="Скачивание файла из ECM и отправка в OCR",
)
def download_to_ocr(request_model: ECMRetrieveRequest) -> list[str]:
    logging.info(f"download to ocr: {request_model}")
    downloaded_files: list[ECMDownloadedFile] = ecm_client.retrieve_files(request_model)
    files_names = [file.file_name for file in downloaded_files]
    logging.info(f"download to ocr: {files_names}")
    if not downloaded_files:
        raise HTTPException(status_code=404, detail="ECM не вернул ни одного файла")

    results = []
    for file in downloaded_files:
        # corr_id — любой UUID. Можно один общий, можно по файлу.
        corr_id = uuid.uuid4()

        work_id = ocr_processor.process_file(
            file_bytes=file.content,
            corr_id=corr_id,
        )

        results.append(work_id)

    logging.info(f"download to ocr: {results}")
    return results
