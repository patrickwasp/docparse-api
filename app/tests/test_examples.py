"""
Generates example outputs for docs/examples/ using sample.pdf.

These tests call the live API and write real response payloads to disk so
the example files stay in sync with deployed API behaviour. They are also
a smoke test for all three endpoints against a plain, non-OCR'd PDF.

Output directory is controlled by the EXAMPLES_DIR environment variable
(set in docker-compose.test.yaml). When running outside Docker it defaults
to <repo_root>/docs/examples/ relative to the test file location.
"""

import json
import os
from pathlib import Path

import httpx

EXAMPLES_DIR = Path(os.environ.get(
    "EXAMPLES_DIR",
    Path(__file__).parent.parent.parent / "docs" / "examples",
))


class TestExamples:
    def test_ocr_pdf_example(self, client: httpx.Client, plain_pdf: bytes):
        response = client.post(
            "/v1/ocr?force_ocr=true",
            files={"file": ("sample.pdf", plain_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        assert response.content[:4] == b"%PDF"

        EXAMPLES_DIR.mkdir(parents=True, exist_ok=True)
        (EXAMPLES_DIR / "sample-ocr.pdf").write_bytes(response.content)

    def test_ocr_text_example(self, client: httpx.Client, plain_pdf: bytes):
        response = client.post(
            "/v1/ocr/text?force_ocr=true",
            files={"file": ("sample.pdf", plain_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        body = response.json()
        assert "text" in body
        assert len(body["text"].strip()) > 0

        EXAMPLES_DIR.mkdir(parents=True, exist_ok=True)
        (EXAMPLES_DIR / "sample-ocr-text.json").write_text(
            json.dumps(body, indent=2, ensure_ascii=False)
        )

    def test_parse_text_example(self, client: httpx.Client, plain_pdf: bytes):
        response = client.post(
            "/v1/parse",
            files={"file": ("sample.pdf", plain_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        body = response.json()
        assert "text" in body

        EXAMPLES_DIR.mkdir(parents=True, exist_ok=True)
        (EXAMPLES_DIR / "sample-parse-text.json").write_text(
            json.dumps(body, indent=2, ensure_ascii=False)
        )

    def test_parse_json_example(self, client: httpx.Client, plain_pdf: bytes):
        response = client.post(
            "/v1/parse?format=json",
            files={"file": ("sample.pdf", plain_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        body = response.json()
        assert body is not None

        EXAMPLES_DIR.mkdir(parents=True, exist_ok=True)
        (EXAMPLES_DIR / "sample-parse.json").write_text(
            json.dumps(body, indent=2, ensure_ascii=False)
        )
