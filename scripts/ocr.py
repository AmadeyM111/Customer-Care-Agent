import argparse
import json
import os
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC))

os.chdir(PROJECT_ROOT)


SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp"}


# ---------------------------------------------------------------------------
# Хранилище результата колбэка
# ---------------------------------------------------------------------------

class _CallbackResult:
    def __init__(self) -> None:
        self.event = threading.Event()
        self.pages: list[str] = []
        self.error: Optional[str] = None
        self.work_id: Optional[str] = None


# ---------------------------------------------------------------------------
# HTTP-обработчик колбэка от SberOCR
# ---------------------------------------------------------------------------

class _OCRCallbackHandler(BaseHTTPRequestHandler):
    """Принимает POST /results — колбэк от SberOCR с распознанным текстом."""

    result_store: _CallbackResult  # задаётся снаружи перед стартом сервера

    def log_message(self, fmt: str, *args) -> None:  # noqa: ANN002
        # Тихий режим — не засорять консоль access-логами
        pass

    def do_POST(self) -> None:  # noqa: N802
        content_type = self.headers.get("Content-Type", "")
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length) if content_length else b""

        try:
            pages, error, work_id = _parse_ocr_callback(content_type, body)
            self.result_store.pages = pages
            self.result_store.error = error
            self.result_store.work_id = work_id
        except Exception as exc:
            self.result_store.error = f"Ошибка разбора колбэка: {exc}"
        finally:
            self.result_store.event.set()

        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"isSuccess":true}')

    def do_GET(self) -> None:  # noqa: N802
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OCR callback server is running")


def _parse_ocr_callback(content_type: str, body: bytes) -> tuple[list[str], Optional[str], Optional[str]]:
    """
    Разбирает тело колбэка и возвращает (pages, error, work_id).

    SberOCR шлёт multipart/form-data с полями:
      info  — JSON OCRResultInfo  {workId, isSuccessful, errorMessage}
      files — JSON ResultModelOCR {pages: [{text, ...}, ...]}
    """
    from infrastructure.ocr.models import OCRResultInfo, ResultModelOCR

    if "multipart/form-data" in content_type:
        fields = _parse_multipart(content_type, body)
        info_raw = fields.get("info", b"")
        files_raw = fields.get("files", b"")
    elif "application/json" in content_type:
        # Нестандартный формат — весь body как JSON
        data = json.loads(body)
        info_raw = json.dumps(data.get("info", {})).encode()
        files_raw = json.dumps(data.get("files", {})).encode()
    else:
        raise ValueError(f"Неожиданный Content-Type: {content_type!r}")

    if isinstance(info_raw, str):
        info_raw = info_raw.encode()
    if isinstance(files_raw, str):
        files_raw = files_raw.encode()

    valid_info = OCRResultInfo.model_validate_json(info_raw)
    work_id = str(valid_info.workId)

    if not valid_info.isSuccessful:
        msg = valid_info.errorMessage or "OCR вернул isSuccessful=false"
        return [], msg, work_id

    valid_files = ResultModelOCR.model_validate_json(files_raw)
    pages = [p.text for p in valid_files.pages]
    return pages, None, work_id


def _parse_multipart(content_type: str, body: bytes) -> dict[str, bytes]:
    """Упрощённый парсер multipart/form-data для текстовых полей."""
    # Извлекаем boundary
    boundary = None
    for part in content_type.split(";"):
        part = part.strip()
        if part.startswith("boundary="):
            boundary = part[len("boundary="):].strip('"').encode()
            break

    if boundary is None:
        raise ValueError("Не найден boundary в Content-Type")

    result: dict[str, bytes] = {}
    delimiter = b"--" + boundary
    parts = body.split(delimiter)

    for raw_part in parts[1:]:  # первый — пустой, последний — "--"
        if raw_part.strip() in (b"", b"--", b"--\r\n"):
            continue
        # Отделяем заголовки от тела
        sep = b"\r\n\r\n"
        sep_idx = raw_part.find(sep)
        if sep_idx == -1:
            sep = b"\n\n"
            sep_idx = raw_part.find(sep)
        if sep_idx == -1:
            continue

        headers_raw = raw_part[:sep_idx].decode(errors="replace")
        value = raw_part[sep_idx + len(sep):]
        # Убираем завершающий \r\n
        if value.endswith(b"\r\n"):
            value = value[:-2]

        # Извлекаем имя поля из Content-Disposition
        field_name = None
        for line in headers_raw.splitlines():
            if "Content-Disposition" in line and 'name="' in line:
                start = line.index('name="') + 6
                end = line.index('"', start)
                field_name = line[start:end]
                break

        if field_name:
            result[field_name] = value

    return result


# ---------------------------------------------------------------------------
# Запуск/остановка сервера колбэка
# ---------------------------------------------------------------------------

def _start_callback_server(port: int, result_store: _CallbackResult) -> HTTPServer:
    """Запускает сервер в фоновом потоке и возвращает экземпляр."""

    class _Handler(_OCRCallbackHandler):
        pass

    _Handler.result_store = result_store

    server = HTTPServer(("0.0.0.0", port), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


# ---------------------------------------------------------------------------
# Основная логика
# ---------------------------------------------------------------------------

def run(
    input_path: Path,
    output_path: Path,
    port: int,
    timeout: int,
    separator: str,
    page_numbers: bool,
) -> int:
    from infrastructure.ocr.ocr import ocr_processor

    if not input_path.exists():
        print(f"[ОШИБКА] Файл не найден: {input_path}", file=sys.stderr)
        return 1

    if input_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        print(
            f"[ПРЕДУПРЕЖДЕНИЕ] Нестандартное расширение: {input_path.suffix}. "
            f"Поддерживаются: {', '.join(sorted(SUPPORTED_EXTENSIONS))}",
            file=sys.stderr,
        )

    result_store = _CallbackResult()

    print(f"[INFO] Запуск сервера колбэка на порту {port}...")
    server = _start_callback_server(port, result_store)

    corr_id = uuid.uuid4()
    file_bytes = input_path.read_bytes()

    print(f"[INFO] Отправка файла в OCR: {input_path.name} (corr_id={corr_id})")
    try:
        work_id = ocr_processor.process_file(file_bytes, corr_id)
    except Exception as exc:
        server.shutdown()
        print(f"[ОШИБКА] Не удалось отправить файл в OCR: {exc}", file=sys.stderr)
        return 1

    print(f"[INFO] Файл отправлен. work_id={work_id}")
    print(f"[INFO] Ожидание ответа OCR (таймаут {timeout}с)...")

    received = result_store.event.wait(timeout=timeout)
    server.shutdown()

    if not received:
        print(
            f"[ОШИБКА] Таймаут {timeout}с истёк — колбэк от OCR не получен.\n"
            "Убедитесь, что SberOCR может достучаться до этой машины на указанном порту.",
            file=sys.stderr,
        )
        return 1

    if result_store.error:
        print(f"[ОШИБКА] OCR вернул ошибку: {result_store.error}", file=sys.stderr)
        return 1

    pages = result_store.pages
    if not pages:
        print("[ПРЕДУПРЕЖДЕНИЕ] OCR вернул 0 страниц. Файл пустой или нераспознан.", file=sys.stderr)

    # Формируем текст
    parts: list[str] = []
    for i, text in enumerate(pages, start=1):
        if page_numbers:
            parts.append(f"=== Страница {i} ===\n{text}")
        else:
            parts.append(text)

    full_text = separator.join(parts)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(full_text, encoding="utf-8")

    print(f"[INFO] Готово. Распознано страниц: {len(pages)}. Результат: {output_path}")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Отправить файл в SberOCR и сохранить распознанный текст в .txt",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("input_file", help="Путь к входному файлу (PDF/изображение)")
    parser.add_argument(
        "output_file",
        nargs="?",
        default=None,
        help="Путь к выходному .txt файлу (по умолчанию: рядом с входным с расширением .txt)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Порт для приёма OCR-колбэка (по умолчанию: 8765)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=180,
        help="Таймаут ожидания колбэка в секундах (по умолчанию: 180)",
    )
    parser.add_argument(
        "--separator",
        default="\n\n",
        help="Разделитель между страницами (по умолчанию: пустая строка)",
    )
    parser.add_argument(
        "--page-numbers",
        action="store_true",
        help="Добавить заголовок '=== Страница N ===' перед каждой страницей",
    )

    args = parser.parse_args()

    input_path = Path(args.input_file).expanduser().resolve()

    if args.output_file:
        output_path = Path(args.output_file).expanduser().resolve()
    else:
        output_path = input_path.with_suffix(".txt")

    return run(
        input_path=input_path,
        output_path=output_path,
        port=args.port,
        timeout=args.timeout,
        separator=args.separator,
        page_numbers=args.page_numbers,
    )


if __name__ == "__main__":
    raise SystemExit(main())
