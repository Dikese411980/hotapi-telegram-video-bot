"""Minimal async HTTP client for the HotAPI v1 REST gateway."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from bot.models import (
    build_image_to_video_request,
    build_text_to_image_request,
    build_text_to_video_request,
)

ACTIVE_TASK_STATUSES = frozenset({"pending", "queued", "processing"})
FAILED_TASK_STATUSES = frozenset({"failed", "cancelled", "expired"})
TERMINAL_TASK_STATUSES = FAILED_TASK_STATUSES | frozenset({"succeeded"})


class HotAPIError(Exception):
    """Base error raised for HotAPI transport, response, or task failures."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        code: str | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.retry_after = retry_after


class AuthenticationError(HotAPIError):
    """HTTP 401 or 403 authentication failure."""


class InsufficientCreditsError(HotAPIError):
    """HTTP 402 wallet or API key credit balance too low."""


class RateLimitError(HotAPIError):
    """HTTP 429 rate limit exceeded."""


class TaskFailedError(HotAPIError):
    """Task reached `failed`, `cancelled`, or `expired` terminal status."""

    def __init__(self, task: dict[str, Any]) -> None:
        self.task = task
        err = task.get("error") if isinstance(task.get("error"), dict) else {}
        code = err.get("code")
        msg = err.get("message") or f"Task {task.get('id')} ended with status {task.get('status')}"
        super().__init__(msg, code=code)


class TaskTimeoutError(HotAPIError):
    """Client polling deadline exceeded before reaching a terminal status."""

    def __init__(self, task_id: str, timeout_seconds: float) -> None:
        self.task_id = task_id
        super().__init__(f"Task {task_id} did not finish within {timeout_seconds:.0f}s")


def extract_asset_url(task: dict[str, Any], *, media_kind: str = "video") -> str | None:
    """Extract the primary hosted CDN asset URL from a succeeded task response."""
    output = task.get("output")
    if not isinstance(output, dict):
        return None
    assets = output.get("assets")
    if not isinstance(assets, list):
        return None

    fallback_url: str | None = None
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        url = asset.get("url")
        if not isinstance(url, str) or not url:
            continue
        role = asset.get("role")
        asset_type = str(asset.get("type") or "").lower()
        # Skip auxiliary last-frame JPEG thumbnail when picking a video URL.
        if media_kind == "video" and role == "last_frame":
            continue
        if media_kind == "video" and (
            "video" in asset_type or url.lower().endswith((".mp4", ".mov"))
        ):
            return url
        if media_kind == "image" and (
            "image" in asset_type or url.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
        ):
            return url
        if fallback_url is None:
            fallback_url = url
    return fallback_url


def _parse_error_payload(response: httpx.Response) -> tuple[str, str | None]:
    try:
        data = response.json()
    except ValueError:
        text = response.text.strip()
        return (text[:300] or f"HTTP {response.status_code}", None)

    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            msg = str(err.get("message") or data.get("message") or f"HTTP {response.status_code}")
            code = err.get("code")
            return msg, str(code) if code is not None else None
        if isinstance(data.get("message"), str):
            return data["message"], None
    return f"HTTP {response.status_code}", None


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    try:
        parsed = float(header_value.strip())
    except ValueError:
        return None
    return max(0.0, parsed)


def _raise_for_status(response: httpx.Response) -> None:
    if response.is_success:
        return
    message, code = _parse_error_payload(response)
    retry_after = _parse_retry_after(response.headers.get("Retry-After"))
    status = response.status_code
    if status in (401, 403):
        raise AuthenticationError(message, status_code=status, code=code)
    if status == 402:
        raise InsufficientCreditsError(message, status_code=status, code=code)
    if status == 429:
        raise RateLimitError(message, status_code=status, code=code, retry_after=retry_after)
    raise HotAPIError(message, status_code=status, code=code, retry_after=retry_after)


class HotAPIClient:
    """Async client using `Authorization: Bearer <HOTAPI_API_KEY>`."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://api.hotapi.ai",
        request_timeout_seconds: float = 30.0,
        poll_interval_seconds: float = 4.0,
        task_timeout_seconds: float = 300.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("api_key must not be empty")
        self.base_url = base_url.rstrip("/")
        self.poll_interval_seconds = poll_interval_seconds
        self.task_timeout_seconds = task_timeout_seconds
        self._http = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {api_key.strip()}",
                "User-Agent": "hotapi-telegram-video-bot/0.1.0",
            },
            timeout=httpx.Timeout(request_timeout_seconds),
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> HotAPIClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def _post_task(
        self,
        path: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        headers: dict[str, str] = {}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        response = await self._http.post(path, json=payload, headers=headers)
        _raise_for_status(response)
        data = response.json()
        if not isinstance(data, dict) or not isinstance(data.get("id"), str):
            raise HotAPIError("Invalid task response payload from HotAPI")
        return data

    async def submit_text_to_video(
        self,
        model: str,
        prompt: str,
        *,
        duration_seconds: int = 5,
        resolution: str | None = None,
        ratio: str = "16:9",
        generate_audio: bool = True,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Submit an async text-to-video task."""
        path, payload = build_text_to_video_request(
            model,
            prompt,
            duration_seconds=duration_seconds,
            resolution=resolution,
            ratio=ratio,
            generate_audio=generate_audio,
        )
        return await self._post_task(path, payload, idempotency_key=idempotency_key)

    async def submit_image_to_video(
        self,
        model: str,
        image_url: str,
        prompt: str = "",
        *,
        duration_seconds: int = 5,
        resolution: str | None = None,
        ratio: str = "adaptive",
        generate_audio: bool = True,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Submit an async image-to-video task."""
        path, payload = build_image_to_video_request(
            model,
            image_url,
            prompt,
            duration_seconds=duration_seconds,
            resolution=resolution,
            ratio=ratio,
            generate_audio=generate_audio,
        )
        return await self._post_task(path, payload, idempotency_key=idempotency_key)

    async def submit_text_to_image(
        self,
        model: str,
        prompt: str,
        *,
        size: str = "2K",
        aspect_ratio: str | None = None,
        width: int = 1024,
        height: int = 1024,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Submit an async text-to-image task."""
        path, payload = build_text_to_image_request(
            model,
            prompt,
            size=size,
            aspect_ratio=aspect_ratio,
            width=width,
            height=height,
        )
        return await self._post_task(path, payload, idempotency_key=idempotency_key)

    async def upload_image(
        self,
        content: bytes,
        *,
        filename: str = "input.jpg",
        content_type: str = "image/jpeg",
    ) -> str:
        """Upload raw image bytes via `POST /v1/uploads` and return the hosted URL."""
        response = await self._http.post(
            "/v1/uploads",
            files={"file": (filename, content, content_type)},
        )
        _raise_for_status(response)
        data = response.json()
        url = data.get("url") if isinstance(data, dict) else None
        if not isinstance(url, str) or not url:
            raise HotAPIError("Upload response missing hosted URL")
        return url

    async def get_task(self, task_id: str) -> dict[str, Any]:
        """Fetch current task state via `GET /v1/tasks/{id}`."""
        response = await self._http.get(f"/v1/tasks/{task_id}")
        _raise_for_status(response)
        data = response.json()
        if not isinstance(data, dict) or not isinstance(data.get("status"), str):
            raise HotAPIError(f"Invalid status payload for task {task_id}")
        return data

    async def wait_for_task(
        self,
        task_id: str,
        *,
        poll_interval_seconds: float | None = None,
        timeout_seconds: float | None = None,
        initial_task: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Poll `GET /v1/tasks/{id}` until terminal status or timeout."""
        interval = (
            self.poll_interval_seconds
            if poll_interval_seconds is None
            else poll_interval_seconds
        )
        timeout = self.task_timeout_seconds if timeout_seconds is None else timeout_seconds
        deadline = time.monotonic() + timeout

        task = initial_task
        while True:
            if task is not None:
                status = str(task.get("status", ""))
                if status == "succeeded":
                    return task
                if status in FAILED_TASK_STATUSES:
                    raise TaskFailedError(task)

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TaskTimeoutError(task_id, timeout)

            await asyncio.sleep(min(interval, remaining))

            try:
                task = await self.get_task(task_id)
            except RateLimitError as exc:
                delay = exc.retry_after if exc.retry_after is not None else max(interval, 2.0)
                if time.monotonic() + delay >= deadline:
                    raise TaskTimeoutError(task_id, timeout) from exc
                await asyncio.sleep(delay)
                task = None

    async def get_balance(self) -> dict[str, Any]:
        """Return API key credit balance via `GET /v1/balance`."""
        response = await self._http.get("/v1/balance")
        _raise_for_status(response)
        data = response.json()
        if not isinstance(data, dict):
            raise HotAPIError("Invalid balance payload from HotAPI")
        return data

    async def download_bytes(self, url: str, *, max_bytes: int = 50 * 1024 * 1024) -> bytes:
        """Download a generated media asset without forwarding the API key header."""
        async with (
            httpx.AsyncClient(
                timeout=self._http.timeout,
                follow_redirects=True,
                headers={"User-Agent": "hotapi-telegram-video-bot/0.1.0"},
            ) as dl_client,
            dl_client.stream("GET", url) as response,
        ):
            response.raise_for_status()
            declared = response.headers.get("Content-Length")
            if declared and declared.isdigit() and int(declared) > max_bytes:
                raise HotAPIError(
                    f"Generated asset exceeds {max_bytes // (1024 * 1024)} MB Telegram limit"
                )
            chunks: list[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > max_bytes:
                    raise HotAPIError(
                        f"Generated asset exceeds {max_bytes // (1024 * 1024)} MB Telegram limit"
                    )
                chunks.append(chunk)
            return b"".join(chunks)
