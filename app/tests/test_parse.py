import httpx


class TestParseEndpoint:
    def test_returns_text_by_default(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/parse",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        body = response.json()
        assert "text" in body
        assert isinstance(body["text"], str)

    def test_text_output_nonempty(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/parse",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        assert len(response.json()["text"].strip()) > 0

    def test_json_format_returns_parseable_structure(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/parse?format=json",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        assert response.json() is not None

    def test_invalid_format_rejected(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/parse?format=xml",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 422

    def test_no_ocr_flag(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/parse?ocr=false",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        assert "text" in response.json()

    def test_target_pages_param(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/parse?target_pages=1",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 200

    def test_dpi_param(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/parse?dpi=200",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 200

    def test_dpi_below_minimum_rejected(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/parse?dpi=10",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 422

    def test_dpi_above_maximum_rejected(self, client: httpx.Client, sample_pdf: bytes):
        response = client.post(
            "/v1/parse?dpi=9999",
            files={"file": ("sample.pdf", sample_pdf, "application/pdf")},
        )
        assert response.status_code == 422

    def test_missing_file_rejected(self, client: httpx.Client):
        response = client.post("/v1/parse")
        assert response.status_code == 422

    def test_rotated_pdf(self, client: httpx.Client, rotated_pdf: bytes):
        response = client.post(
            "/v1/parse",
            files={"file": ("rotated.pdf", rotated_pdf, "application/pdf")},
        )
        assert response.status_code == 200
        assert "text" in response.json()

    def test_num_workers_param(self, client: httpx.Client, plain_pdf: bytes):
        response = client.post(
            "/v1/parse?num_workers=1",
            files={"file": ("sample.pdf", plain_pdf, "application/pdf")},
        )
        assert response.status_code == 200

    def test_max_pages_param(self, client: httpx.Client, plain_pdf: bytes):
        response = client.post(
            "/v1/parse?max_pages=1",
            files={"file": ("sample.pdf", plain_pdf, "application/pdf")},
        )
        assert response.status_code == 200

    def test_no_precise_bbox(self, client: httpx.Client, plain_pdf: bytes):
        response = client.post(
            "/v1/parse?precise_bbox=false",
            files={"file": ("sample.pdf", plain_pdf, "application/pdf")},
        )
        assert response.status_code == 200

    def test_preserve_small_text(self, client: httpx.Client, plain_pdf: bytes):
        response = client.post(
            "/v1/parse?preserve_small_text=true",
            files={"file": ("sample.pdf", plain_pdf, "application/pdf")},
        )
        assert response.status_code == 200

    def test_num_workers_below_minimum_rejected(self, client: httpx.Client, plain_pdf: bytes):
        response = client.post(
            "/v1/parse?num_workers=0",
            files={"file": ("sample.pdf", plain_pdf, "application/pdf")},
        )
        assert response.status_code == 422

    def test_max_pages_below_minimum_rejected(self, client: httpx.Client, plain_pdf: bytes):
        response = client.post(
            "/v1/parse?max_pages=0",
            files={"file": ("sample.pdf", plain_pdf, "application/pdf")},
        )
        assert response.status_code == 422
