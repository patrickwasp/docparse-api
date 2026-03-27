import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
import logging
from typing import TypedDict

import uvicorn
from fastapi import Depends, FastAPI, File, Query, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

app = FastAPI(title="DocParse API", version="1.0.0")


logger = logging.getLogger("docparse_api")
if not logger.handlers:
    logging.basicConfig(level=os.environ.get("DOC_PARSE_LOG_LEVEL", "INFO"))


READ_CHUNK_SIZE = 1024 * 1024
MAX_UPLOAD_SIZE_BYTES = int(
    os.environ.get("DOC_PARSE_MAX_UPLOAD_BYTES", str(50 * 1024 * 1024))
)
SUBPROCESS_TIMEOUT_SECONDS = int(
    os.environ.get("DOC_PARSE_SUBPROCESS_TIMEOUT_SECONDS", "300")
)
DEBUG_ERRORS = os.environ.get("DOC_PARSE_DEBUG", "false").lower() in {
    "1",
    "true",
    "yes",
    "on",
}
TEMP_DIR = os.environ.get("DOC_PARSE_TEMP_DIR")

ALLOWED_PDF_CONTENT_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",
}
ALLOWED_PARSE_CONTENT_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-powerpoint",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/vnd.oasis.opendocument.text",
    "application/vnd.oasis.opendocument.spreadsheet",
    "application/vnd.oasis.opendocument.presentation",
    "text/plain",
    "text/csv",
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/tiff",
    "application/octet-stream",
}
ALLOWED_PARSE_EXTENSIONS = {
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".odt",
    ".ods",
    ".odp",
    ".txt",
    ".rtf",
    ".csv",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".tif",
    ".tiff",
}


class ApiError(Exception):
    def __init__(
        self, status_code: int, code: str, message: str, details: str | None = None
    ):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    payload = {
        "error": {
            "code": exc.code,
            "message": exc.message,
        }
    }
    if exc.details:
        payload["error"]["details"] = exc.details
    return JSONResponse(status_code=exc.status_code, content=payload)


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    logger.exception("unexpected_error path=%s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "internal_error",
                "message": "Unexpected server error",
            }
        },
    )


@dataclass
class CommandResult:
    returncode: int
    stdout: str
    stderr: str
    duration_seconds: float


@app.get("/health")
async def health():
    return {"status": "ok"}


class OCROptions(BaseModel):
    language: str = Query("eng")
    output_type: str = Query("pdfa", pattern="^(pdfa|pdf|pdfa-1|pdfa-2|pdfa-3|none)$")
    rotate_pages: bool = Query(False)
    deskew: bool = Query(False)
    clean: bool = Query(False)
    clean_final: bool = Query(False)
    force_ocr: bool = Query(False)
    skip_text: bool = Query(False)
    optimize: int = Query(1, ge=0, le=3)


class LiteParseOptions(BaseModel):
    format: str = Query("text", pattern="^(text|json)$")
    ocr: bool = Query(True)
    language: str = Query("en")
    target_pages: str | None = Query(None)
    dpi: int = Query(150, ge=72, le=600)
    ocr_server_url: str | None = Query(None)
    num_workers: int | None = Query(None, ge=1)
    max_pages: int | None = Query(None, ge=1)
    precise_bbox: bool = Query(True)
    preserve_small_text: bool = Query(False)
    password: str | None = Query(None)


class TempDirKwargs(TypedDict, total=False):
    dir: str


def _tempdir_kwargs() -> TempDirKwargs:
    return {"dir": TEMP_DIR} if TEMP_DIR else {}


def _normalize_filename(filename: str | None) -> str:
    if not filename:
        raise ApiError(
            status_code=400, code="invalid_filename", message="File name is required"
        )
    sanitized = os.path.basename(filename.strip())
    if sanitized in {"", ".", ".."}:
        raise ApiError(
            status_code=400, code="invalid_filename", message="File name is invalid"
        )
    if any(ch in sanitized for ch in ["/", "\\", "\x00"]):
        raise ApiError(
            status_code=400, code="invalid_filename", message="File name is invalid"
        )
    return sanitized


def _safe_download_filename(filename: str) -> str:
    stem, _ = os.path.splitext(filename)
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", stem).strip("._") or "document"
    return f"{stem}.pdf"


def _content_type(upload: UploadFile) -> str:
    return (upload.content_type or "").split(";")[0].strip().lower()


def _validate_content_type(upload: UploadFile, allowed: set[str], endpoint: str):
    ctype = _content_type(upload)
    if not ctype:
        raise ApiError(
            status_code=415,
            code="unsupported_media_type",
            message=f"Content-Type is required for {endpoint}",
        )
    if ctype not in allowed:
        raise ApiError(
            status_code=415,
            code="unsupported_media_type",
            message=f"Unsupported file content type for {endpoint}",
            details=f"Received '{ctype}'",
        )


def _validate_pdf_contract(upload: UploadFile, filename: str, endpoint: str):
    _validate_content_type(upload, ALLOWED_PDF_CONTENT_TYPES, endpoint)
    if not filename.lower().endswith(".pdf"):
        raise ApiError(
            status_code=415,
            code="unsupported_media_type",
            message=f"{endpoint} accepts PDF files only",
        )


def _validate_parse_contract(upload: UploadFile, filename: str):
    _validate_content_type(upload, ALLOWED_PARSE_CONTENT_TYPES, "/v1/parse")
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_PARSE_EXTENSIONS:
        raise ApiError(
            status_code=415,
            code="unsupported_media_type",
            message="Unsupported file extension for /v1/parse",
            details=f"Received '{ext or '<none>'}'",
        )


async def _write_upload_to_disk(upload: UploadFile, destination: str) -> int:
    total_bytes = 0
    with open(destination, "wb") as f:
        while True:
            chunk = await upload.read(READ_CHUNK_SIZE)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > MAX_UPLOAD_SIZE_BYTES:
                raise ApiError(
                    status_code=413,
                    code="payload_too_large",
                    message="Uploaded file exceeds max allowed size",
                    details=f"Max allowed bytes: {MAX_UPLOAD_SIZE_BYTES}",
                )
            f.write(chunk)
    return total_bytes


def _verify_pdf_magic(path: str, endpoint: str):
    with open(path, "rb") as f:
        signature = f.read(5)
    if signature != b"%PDF-":
        raise ApiError(
            status_code=415,
            code="unsupported_media_type",
            message=f"{endpoint} accepts PDF files only",
            details="File does not have a valid PDF signature",
        )


def _format_error_details(stderr: str) -> str:
    cleaned = (stderr or "").strip()
    if not cleaned:
        return "No stderr output"
    if DEBUG_ERRORS:
        return cleaned[:4000]
    return cleaned.splitlines()[0][:400]


def _run_command(command: list[str], processing_name: str) -> CommandResult:
    start = time.monotonic()
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        raise ApiError(
            status_code=504,
            code="processing_timeout",
            message=f"{processing_name} timed out",
            details=f"Exceeded {SUBPROCESS_TIMEOUT_SECONDS}s",
        )

    duration = time.monotonic() - start
    if result.returncode != 0:
        raise ApiError(
            status_code=422,
            code="processing_failed",
            message=f"{processing_name} failed",
            details=_format_error_details(result.stderr),
        )

    return CommandResult(
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
        duration_seconds=duration,
    )


def _log_request(
    endpoint: str,
    filename: str,
    size_bytes: int,
    duration_seconds: float,
    success: bool,
    exit_code: int | None,
):
    logger.info(
        "endpoint=%s filename=%s size_bytes=%d duration_ms=%.2f success=%s exit_code=%s",
        endpoint,
        filename,
        size_bytes,
        duration_seconds * 1000,
        success,
        exit_code if exit_code is not None else "n/a",
    )


@app.on_event("startup")
async def startup_checks():
    required_binaries = ("ocrmypdf", "pdftotext", "lit")
    missing = [binary for binary in required_binaries if shutil.which(binary) is None]
    if missing:
        raise RuntimeError(f"Missing required binaries: {', '.join(missing)}")


def _build_ocrmypdf_command(
    options: OCROptions, input_path: str, output_path: str
) -> list[str]:
    command = [
        "ocrmypdf",
        f"--language={options.language}",
        f"--output-type={options.output_type}",
    ]
    if options.rotate_pages:
        command.append("--rotate-pages")
    if options.deskew:
        command.append("--deskew")
    if options.clean:
        command.append("--clean")
    if options.clean_final:
        command.append("--clean-final")
    if options.force_ocr:
        command.append("--force-ocr")
    if options.skip_text:
        command.append("--skip-text")
    command.extend([f"--optimize={options.optimize}", input_path, output_path])
    return command


@app.post("/v1/ocr")
async def ocr_pdf(
    file: UploadFile = File(...),
    options: OCROptions = Depends(),
):
    started = time.monotonic()
    exit_code = None
    size_bytes = 0
    filename = _normalize_filename(file.filename)
    _validate_pdf_contract(file, filename, "/v1/ocr")

    try:
        with tempfile.TemporaryDirectory(**_tempdir_kwargs()) as tmpdir:
            input_path = os.path.join(tmpdir, "input.pdf")
            output_path = os.path.join(tmpdir, "output.pdf")

            size_bytes = await _write_upload_to_disk(file, input_path)
            _verify_pdf_magic(input_path, "/v1/ocr")

            ocr_result = _run_command(
                _build_ocrmypdf_command(options, input_path, output_path),
                processing_name="ocrmypdf",
            )
            exit_code = ocr_result.returncode

            with open(output_path, "rb") as f:
                pdf_data = f.read()

        _log_request(
            endpoint="/v1/ocr",
            filename=filename,
            size_bytes=size_bytes,
            duration_seconds=time.monotonic() - started,
            success=True,
            exit_code=exit_code,
        )
        return StreamingResponse(
            io.BytesIO(pdf_data),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename={_safe_download_filename(filename)}"
            },
        )
    except ApiError:
        _log_request(
            endpoint="/v1/ocr",
            filename=filename,
            size_bytes=size_bytes,
            duration_seconds=time.monotonic() - started,
            success=False,
            exit_code=exit_code,
        )
        raise


@app.post("/v1/ocr/text")
async def ocr_extract_text(
    file: UploadFile = File(...),
    options: OCROptions = Depends(),
):
    started = time.monotonic()
    exit_code = None
    size_bytes = 0
    filename = _normalize_filename(file.filename)
    _validate_pdf_contract(file, filename, "/v1/ocr/text")

    try:
        with tempfile.TemporaryDirectory(**_tempdir_kwargs()) as tmpdir:
            input_path = os.path.join(tmpdir, "input.pdf")
            output_path = os.path.join(tmpdir, "output.pdf")
            txt_path = os.path.join(tmpdir, "output.txt")

            size_bytes = await _write_upload_to_disk(file, input_path)
            _verify_pdf_magic(input_path, "/v1/ocr/text")

            ocr_result = _run_command(
                _build_ocrmypdf_command(options, input_path, output_path),
                processing_name="ocrmypdf",
            )

            txt_result = _run_command(
                ["pdftotext", output_path, txt_path],
                processing_name="pdftotext",
            )
            exit_code = txt_result.returncode if txt_result else ocr_result.returncode

            with open(txt_path, "r", encoding="utf-8", errors="replace") as f:
                payload = {"text": f.read()}

        _log_request(
            endpoint="/v1/ocr/text",
            filename=filename,
            size_bytes=size_bytes,
            duration_seconds=time.monotonic() - started,
            success=True,
            exit_code=exit_code,
        )
        return payload
    except ApiError:
        _log_request(
            endpoint="/v1/ocr/text",
            filename=filename,
            size_bytes=size_bytes,
            duration_seconds=time.monotonic() - started,
            success=False,
            exit_code=exit_code,
        )
        raise


@app.post("/v1/parse")
async def parse_document(
    file: UploadFile = File(...),
    options: LiteParseOptions = Depends(),
):
    started = time.monotonic()
    exit_code = None
    size_bytes = 0
    filename = _normalize_filename(file.filename)
    _validate_parse_contract(file, filename)

    suffix = os.path.splitext(filename)[1] or ".pdf"

    try:
        with tempfile.TemporaryDirectory(**_tempdir_kwargs()) as tmpdir:
            input_path = os.path.join(tmpdir, f"input{suffix}")
            size_bytes = await _write_upload_to_disk(file, input_path)

            command = [
                "lit",
                "parse",
                input_path,
                "--format",
                options.format,
                "--ocr-language",
                options.language,
                f"--dpi={options.dpi}",
                "-q",
            ]
            if not options.ocr:
                command.append("--no-ocr")
            if options.ocr_server_url:
                command.extend(["--ocr-server-url", options.ocr_server_url])
            if options.num_workers is not None:
                command.extend(["--num-workers", str(options.num_workers)])
            if options.max_pages is not None:
                command.extend(["--max-pages", str(options.max_pages)])
            if not options.precise_bbox:
                command.append("--no-precise-bbox")
            if options.preserve_small_text:
                command.append("--preserve-small-text")
            if options.password:
                command.extend(["--password", options.password])
            if options.target_pages:
                command.extend(["--target-pages", options.target_pages])

            result = _run_command(command, processing_name="lit parse")
            exit_code = result.returncode

            if options.format == "json":
                payload = json.loads(result.stdout)
            else:
                payload = {"text": result.stdout}

        _log_request(
            endpoint="/v1/parse",
            filename=filename,
            size_bytes=size_bytes,
            duration_seconds=time.monotonic() - started,
            success=True,
            exit_code=exit_code,
        )
        return payload
    except ApiError:
        _log_request(
            endpoint="/v1/parse",
            filename=filename,
            size_bytes=size_bytes,
            duration_seconds=time.monotonic() - started,
            success=False,
            exit_code=exit_code,
        )
        raise


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
