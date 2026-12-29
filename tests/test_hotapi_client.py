"""Unit tests for the async HotAPI HTTP client using httpx.MockTransport."""

from __future__ import annotations

import json

import httpx
import pytest

from bot.hotapi_client import (
    AuthenticationError,
    HotAPIClient,
    InsufficientCreditsError,
    TaskFailedError,
    TaskTimeoutError,
    extract_asset_url,
)


async def test_submit_and_poll_text_to_video() -> None:
    seen_requests: list[httpx.Request] = []
    poll_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal poll_count
        seen_requests.append(request)
        assert request.headers["Authorization"] == "Bearer hk_live_test"

        if (
            request.method == "POST"
            and request.url.path == "/v1/seedance-2.6-flash-spicy/text-to-video"
        ):
            assert request.headers["Idempotency-Key"] == "idem-1"
            body = json.loads(request.content)
            assert body["prompt"] == "city skyline at dawn"
            return httpx.Response(
                202,
                json={"id": "task_123", "object": "task", "status": "queued"},
            )

        if request.method == "GET" and request.url.path == "/v1/tasks/task_123":
            poll_count += 1
            if poll_count == 1:
                return httpx.Response(200, json={"id": "task_123", "status": "processing"})
            return httpx.Response(
                200,
                json={
                    "id": "task_123",
                    "status": "succeeded",
                    "actual_credits_cost": 400,
                    "output": {
                        "assets": [
                            {"type": "image", "role": "last_frame", "url": "https://cdn.hotapi.ai/thumb.jpg"},
                            {"type": "video", "url": "https://cdn.hotapi.ai/video.mp4"},
                        ]
                    },
                },
            )
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    transport = httpx.MockTransport(handler)
    async with HotAPIClient(
        "hk_live_test",
        poll_interval_seconds=0.01,
        task_timeout_seconds=2.0,
        transport=transport,
    ) as client:
        created = await client.submit_text_to_video(
            "seedance-2.6-flash-spicy",
            "city skyline at dawn",
            idempotency_key="idem-1",
        )
        finished = await client.wait_for_task(created["id"], initial_task=created)

    assert finished["status"] == "succeeded"
    assert extract_asset_url(finished, media_kind="video") == "https://cdn.hotapi.ai/video.mp4"
    assert poll_count == 2
    assert len(seen_requests) == 3


async def test_upload_image_and_get_balance() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/v1/uploads":
            assert b"fake-jpeg-bytes" in request.content
            return httpx.Response(
                200,
                json={"url": "https://cdn.hotapi.ai/uploads/abc.jpg", "expires_at": 1999999999},
            )
        if request.method == "GET" and request.url.path == "/v1/balance":
            return httpx.Response(
                200,
                json={"status": "active", "remaining_credits": 12500, "remaining_usd": 12.5},
            )
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    async with HotAPIClient("hk_live_test", transport=httpx.MockTransport(handler)) as client:
        uploaded_url = await client.upload_image(b"fake-jpeg-bytes", filename="photo.jpg")
        balance = await client.get_balance()

    assert uploaded_url == "https://cdn.hotapi.ai/uploads/abc.jpg"
    assert balance["remaining_credits"] == 12500


async def test_error_mapping_and_failed_task() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/balance":
            return httpx.Response(
                401,
                json={"error": {"message": "Invalid API key", "code": "invalid_key"}},
            )
        if request.url.path == "/v1/seedream-5.5-spicy/text-to-image":
            return httpx.Response(
                402,
                json={"error": {"message": "Balance too low", "code": "insufficient_credits"}},
            )
        if request.url.path == "/v1/tasks/task_fail":
            return httpx.Response(
                200,
                json={
                    "id": "task_fail",
                    "status": "failed",
                    "error": {
                        "type": "provider_error",
                        "code": "generation_failed",
                        "message": "Boom",
                    },
                },
            )
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    async with HotAPIClient(
        "hk_live_test",
        poll_interval_seconds=0.01,
        task_timeout_seconds=1.0,
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(AuthenticationError, match="Invalid API key"):
            await client.get_balance()
        with pytest.raises(InsufficientCreditsError, match="Balance too low"):
            await client.submit_text_to_image("seedream-5.5-spicy", "sunset")
        with pytest.raises(TaskFailedError, match="Boom"):
            await client.wait_for_task("task_fail")


async def test_wait_handles_429_retry_after_and_timeout() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "0"},
                json={"error": {"message": "Too many requests", "code": "rpm_exceeded"}},
            )
        return httpx.Response(200, json={"id": "task_slow", "status": "processing"})

    async with HotAPIClient(
        "hk_live_test",
        poll_interval_seconds=0.01,
        task_timeout_seconds=0.05,
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(TaskTimeoutError, match="task_slow"):
            await client.wait_for_task("task_slow")
    assert calls >= 2
