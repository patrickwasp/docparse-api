import os
from pathlib import Path

import httpx
import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")


@pytest.fixture(scope="session")
def client() -> httpx.Client:
    with httpx.Client(base_url=BASE_URL, timeout=120.0) as c:
        yield c


@pytest.fixture(scope="session")
def sample_pdf() -> bytes:
    return (FIXTURES_DIR / "sample_text.pdf").read_bytes()


@pytest.fixture(scope="session")
def plain_pdf() -> bytes:
    return (FIXTURES_DIR / "sample.pdf").read_bytes()


@pytest.fixture(scope="session")
def rotated_pdf() -> bytes:
    return (FIXTURES_DIR / "sample_rotated.pdf").read_bytes()
