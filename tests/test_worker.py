"""Unit tests for worker.check_sites.check_one() and error classification."""

import asyncio
import socket
import ssl

import httpx

from worker.check_sites import check_one

SITE = {"id": 1, "url": "https://example.com/", "expected_status": 200}


def _run_check(handler) -> dict:
    async def _go() -> dict:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            return await check_one(client, SITE)

    return asyncio.run(_go())


def test_check_one_success_records_status_and_latency() -> None:
    result = _run_check(lambda req: httpx.Response(200))

    assert result["site_id"] == 1
    assert result["ok"] is True
    assert result["status_code"] == 200
    assert isinstance(result["latency_ms"], int)
    assert result["latency_ms"] >= 0
    assert result["error"] is None


def test_check_one_unexpected_status_records_status_error() -> None:
    result = _run_check(lambda req: httpx.Response(503))

    assert result["ok"] is False
    assert result["status_code"] == 503
    assert isinstance(result["latency_ms"], int)
    assert result["error"] == "status: expected 200, got 503"


def test_check_one_timeout_stores_null_status_and_latency() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=req)

    result = _run_check(handler)

    assert result["ok"] is False
    assert result["status_code"] is None
    assert result["latency_ms"] is None
    assert result["error"].startswith("timeout:")


def test_check_one_dns_failure_classified_as_dns() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("name resolution failed", request=req) from socket.gaierror(
            "getaddrinfo failed"
        )

    result = _run_check(handler)

    assert result["ok"] is False
    assert result["status_code"] is None
    assert result["latency_ms"] is None
    assert result["error"].startswith("dns:")


def test_check_one_tls_failure_classified_as_tls() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("certificate verify failed", request=req) from ssl.SSLError(
            "CERTIFICATE_VERIFY_FAILED"
        )

    result = _run_check(handler)

    assert result["ok"] is False
    assert result["status_code"] is None
    assert result["latency_ms"] is None
    assert result["error"].startswith("tls:")


def test_check_one_connection_refused_classified_as_connection() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=req)

    result = _run_check(handler)

    assert result["ok"] is False
    assert result["status_code"] is None
    assert result["latency_ms"] is None
    assert result["error"].startswith("connection:")
