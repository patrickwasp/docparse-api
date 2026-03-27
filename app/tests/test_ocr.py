import httpx


class TestOCREndpoint:
    def test_returns_pdf(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/ocr?skip_text=true",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert response.content[:4] == b"%PDF"

    def test_content_disposition_filename(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/ocr?skip_text=true",
            files={"file": ("my_doc.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        assert "my_doc.pdf" in response.headers["content-disposition"]

    def test_force_ocr(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/ocr?force_ocr=true",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        assert response.content[:4] == b"%PDF"

    def test_output_type_pdf(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/ocr?output_type=pdf&skip_text=true",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        assert response.content[:4] == b"%PDF"

    def test_invalid_output_type_rejected(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/ocr?output_type=invalid",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 422

    def test_optimize_range_validated(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/ocr?optimize=9",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 422

    def test_missing_file_rejected(self, client: httpx.Client):
        response = client.post("/v1/ocr")
        assert response.status_code == 422

    def test_with_rotated_pdf(self, client: httpx.Client, rotated_pdf: bytes):
        response = client.post(
            "/v1/ocr?rotate_pages=true&skip_text=true",
            files={"file": ("rotated.pdf", rotated_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        assert response.content[:4] == b"%PDF"

    def test_prior_ocr_without_flags_returns_error(self, client: httpx.Client, sample_pdf: bytes):
        # sample_text.pdf has embedded text; ocrmypdf errors without --skip-text or --force-ocr
        response = client.post(
            "/v1/ocr",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 422


class TestOCRTextEndpoint:
    def test_returns_text_json(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/ocr/text?skip_text=true",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        body = response.json()
        assert "text" in body
        assert isinstance(body["text"], str)

    def test_force_ocr_extracts_text(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/ocr/text?force_ocr=true",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        assert isinstance(response.json()["text"], str)

    def test_extracted_text_nonempty(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/ocr/text?skip_text=true",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        assert len(response.json()["text"].strip()) > 0

    def test_missing_file_rejected(self, client: httpx.Client):
        response = client.post("/v1/ocr/text")
        assert response.status_code == 422

