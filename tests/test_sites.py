"""POST /sites and GET /sites."""

from fastapi.testclient import TestClient


def test_create_site_returns_the_row_it_created(client: TestClient) -> None:
    response = client.post(
        "/sites",
        json={"url": "https://example.com", "name": "Example"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["url"] == "https://example.com/"
    assert body["name"] == "Example"
    assert body["expected_status"] == 200
    assert body["interval_seconds"] == 60
    assert body["is_active"] is True
    assert body["created_at"].startswith("2026-12-23T15:45:00")


def test_create_site_rejects_a_url_that_does_not_parse(client: TestClient) -> None:
    response = client.post("/sites", json={"url": "not a url", "name": "Broken"})

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["message"].startswith("url:")


def test_create_site_rejects_a_duplicate_url(client: TestClient) -> None:
    client.post("/sites", json={"url": "https://example.com", "name": "Example"})

    response = client.post("/sites", json={"url": "https://example.com", "name": "Again"})

    assert response.status_code == 409
    assert response.json() == {
        "code": "duplicate_url",
        "message": "a site with this url already exists",
    }


def test_list_sites_includes_state_and_last_check_fields(client: TestClient) -> None:
    client.post("/sites", json={"url": "https://example.com", "name": "Example"})

    response = client.get("/sites")

    assert response.status_code == 200
    sites = response.json()
    assert len(sites) == 1
    site = sites[0]
    assert site["url"] == "https://example.com/"
    # Never checked yet: status is null, not "up". The worker has not spoken.
    assert site["status"] is None
    assert site["consecutive_failures"] == 0
    assert site["last_checked_at"] is None
    assert site["last_latency_ms"] is None


def test_list_sites_respects_the_limit(client: TestClient) -> None:
    for index in range(3):
        client.post("/sites", json={"url": f"https://example{index}.com", "name": f"Site {index}"})

    response = client.get("/sites", params={"limit": 2})

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_get_site_returns_single_site_or_404(client: TestClient) -> None:
    created = client.post("/sites", json={"url": "https://example.com", "name": "Example"}).json()

    found = client.get(f"/sites/{created['id']}")
    assert found.status_code == 200
    assert found.json()["name"] == "Example"

    missing = client.get("/sites/999")
    assert missing.status_code == 404
    assert missing.json()["code"] == "not_found"


def test_patch_site_updates_only_supplied_fields(client: TestClient) -> None:
    created = client.post("/sites", json={"url": "https://example.com", "name": "Example"}).json()

    response = client.patch(
        f"/sites/{created['id']}",
        json={"name": "Renamed", "is_active": False},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Renamed"
    assert body["is_active"] is False
    assert body["expected_status"] == 200


def test_delete_site_removes_site_and_returns_204(client: TestClient) -> None:
    created = client.post("/sites", json={"url": "https://example.com", "name": "Example"}).json()

    deleted = client.delete(f"/sites/{created['id']}")
    assert deleted.status_code == 204

    assert client.get(f"/sites/{created['id']}").status_code == 404
    assert client.delete(f"/sites/{created['id']}").status_code == 404


def test_list_checks_and_alerts_return_404_for_missing_site(client: TestClient) -> None:
    assert client.get("/sites/999/checks").status_code == 404
    assert client.get("/sites/999/alerts").status_code == 404


def test_list_checks_and_alerts_for_existing_site(client: TestClient) -> None:
    created = client.post("/sites", json={"url": "https://example.com", "name": "Example"}).json()

    checks = client.get(f"/sites/{created['id']}/checks")
    alerts = client.get(f"/sites/{created['id']}/alerts")

    assert checks.status_code == 200
    assert checks.json() == []
    assert alerts.status_code == 200
    assert alerts.json() == []
