import uuid

import pytest
from fastapi.testclient import TestClient

from writingroom.main import app


@pytest.fixture(scope="session")
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def unique_email() -> str:
    return f"test-{uuid.uuid4().hex[:12]}@example.com"


@pytest.fixture
def unique_handle() -> str:
    return f"writer-{uuid.uuid4().hex[:10]}"
