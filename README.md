# docparse-api

A self-hosted document parsing and OCR API built on [ocrmypdf](https://github.com/ocrmypdf/OCRmyPDF) and [@llamaindex/liteparse](https://www.npmjs.com/package/@llamaindex/liteparse). Accepts PDF uploads and returns OCR'd PDFs, extracted text, or structured JSON.

---

## Quick Start

```bash
docker compose up --build
```

The API is available at `http://localhost:8013`.

---

## API Reference

### `GET /health`

Liveness check. Returns `{"status": "ok"}` when the service is running.

---

### `POST /v1/ocr`

Run OCR on a PDF and return the OCR'd file.

**Request** — `multipart/form-data`

| Field | Type | Description |
|-------|------|-------------|
| `file` | PDF file | Input PDF |

**Query Parameters**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `language` | string | `eng` | Tesseract language code (e.g. `eng`, `fra`, `deu`) |
| `output_type` | string | `pdfa` | Output format: `pdfa`, `pdf`, `pdfa-1`, `pdfa-2`, `pdfa-3`, `none` |
| `rotate_pages` | bool | `false` | Auto-rotate pages based on detected text orientation |
| `deskew` | bool | `false` | Straighten skewed pages |
| `clean` | bool | `false` | Clean pages before OCR (unpaper) |
| `clean_final` | bool | `false` | Clean pages in final output |
| `force_ocr` | bool | `false` | Re-OCR even if text is already present |
| `skip_text` | bool | `false` | Skip pages that already have text |
| `optimize` | int | `1` | PDF optimisation level 0–3 |

> **Note:** If the input PDF already contains text, you must pass `force_ocr=true` or `skip_text=true`, otherwise the request returns `422`.

**Response** — `application/pdf`

The OCR'd PDF as a binary download.

**Example**

```bash
curl -X POST "http://localhost:8012/v1/ocr?skip_text=true" \
  -F "file=@document.pdf" \
  -o document-ocr.pdf
```

---

### `POST /v1/ocr/text`

Run OCR on a PDF and return the extracted text.

Accepts the same parameters as `POST /v1/ocr`.

**Response** — `application/json`

```json
{ "text": "Extracted text content..." }
```

**Example**

```bash
curl -X POST "http://localhost:8012/v1/ocr/text?skip_text=true" \
  -F "file=@document.pdf"
```

---

### `POST /v1/parse`

Parse a document using liteparse. Supports PDF and any format LibreOffice can convert (DOCX, XLSX, PPTX, ODT, etc.).

**Request** — `multipart/form-data`

| Field | Type | Description |
|-------|------|-------------|
| `file` | File | Input document |

**Query Parameters**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `format` | string | `text` | Output format: `text` or `json` |
| `ocr` | bool | `true` | Run OCR during parsing |
| `language` | string | `en` | OCR language(s) (e.g. `en`, `fra`) |
| `ocr_server_url` | string | — | HTTP OCR server URL (uses local Tesseract if not provided) |
| `num_workers` | int | — | Pages to OCR in parallel (defaults to CPU cores − 1) |
| `max_pages` | int | — | Maximum pages to parse |
| `target_pages` | string | — | Page range to parse (e.g. `1-5,10,15-20`) |
| `dpi` | int | `150` | Rendering DPI (72–600) |
| `precise_bbox` | bool | `true` | Use precise bounding boxes; set `false` for faster parsing |
| `preserve_small_text` | bool | `false` | Preserve very small text that would otherwise be dropped |
| `password` | string | — | Password for encrypted/protected documents |

**Response** — `application/json`

Text format:
```json
{ "text": "Parsed document content..." }
```

JSON format returns the raw liteparse structured output.

**Example**

```bash
# Extract as plain text
curl -X POST "http://localhost:8012/v1/parse" \
  -F "file=@document.pdf"

# Extract as structured JSON
curl -X POST "http://localhost:8012/v1/parse?format=json" \
  -F "file=@report.docx"
```

---

## Example Outputs

Running the test suite generates example API responses from `sample.pdf` in [`docs/examples/`](docs/examples/):

| File | Description |
|------|-------------|
| `sample-ocr.pdf` | OCR'd PDF from `/v1/ocr` |
| `sample-ocr-text.json` | Extracted text from `/v1/ocr/text` |
| `sample-parse-text.json` | Plain text parse from `/v1/parse` |
| `sample-parse.json` | Structured JSON parse from `/v1/parse?format=json` |

---

## Development

### Project Layout

```
app/
  main.py              # FastAPI application
  tests/
    fixtures/          # Sample PDFs used in tests
    conftest.py        # Shared pytest fixtures
    test_ocr.py        # Tests for /v1/ocr and /v1/ocr/text
    test_parse.py      # Tests for /v1/parse
    test_examples.py   # Generates docs/examples/ outputs
docker/
  docparse-api.dockerfile       # Runtime image
  docparse-api.test.dockerfile  # Test image (extends runtime)
npm/
  package.json         # Pinned liteparse dependency
  package-lock.json    # Reproducible lock file
docs/
  examples/            # Generated example outputs (populated by test suite)
scripts/
  run-tests.sh         # Build both images and run the full test suite
```

### Running Tests

```bash
./scripts/run-tests.sh
```

This builds both the runtime and test images, starts the API, runs all tests against it over the Docker network, then tears everything down. Exit code matches the test result.

Example outputs are written to `docs/examples/` during the test run.

### Python Dependencies

Python dependencies live in `app/requirements.in` and the fully pinned lock
file is `app/requirements.txt`.

Compile the lock file with:

```bash
cd app && ../.venv/bin/pip-compile requirements.in
```

Install the pinned environment locally with:

```bash
.venv/bin/pip install -r app/requirements.txt
```

### Interactive API Docs

With the service running, visit:

- **Swagger UI**: `http://localhost:8012/docs`
- **ReDoc**: `http://localhost:8012/redoc`