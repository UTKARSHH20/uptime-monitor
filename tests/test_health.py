"""GET /health: 200 only when the database answers."""

from fastapi.testclient import TestClient

from tests.conftest import FakeRepo


def test_health_is_ok_when_the_database_answers(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_returns_503_when_the_database_is_down(
    client: TestClient, repo: FakeRepo
) -> None:
    repo.ping_error = RuntimeError("connection refused")

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {
        "code": "database_unavailable",
        "message": "the database did not answer",
    }
