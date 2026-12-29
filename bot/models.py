"""Verified HotAPI model catalog and request-payload builders.

All paths and request body schemas mirror HotAPI's live OpenAPI 3.1.0 gateway spec
at https://api.hotapi.ai/docs/json.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

DEFAULT_VIDEO_MODEL = "seedance-2.6-flash-spicy"
DEFAULT_IMAGE_MODEL = "seedream-5.5-spicy"


@dataclass(frozen=True, slots=True)
class VideoModelSpec:
    slug: str
    display_name: str
    t2v_path: str
    i2v_path: str
    min_duration: int
    max_duration: int
    resolutions: tuple[str, ...]
    default_resolution: str
    supports_i2v_ratio: bool
    summary: str


@dataclass(frozen=True, slots=True)
class ImageModelSpec:
    slug: str
    display_name: str
    t2i_path: str
    kind: str  # "seedream" | "z-image"
    summary: str


VIDEO_MODELS: dict[str, VideoModelSpec] = {
    "seedance-2.6-flash-spicy": VideoModelSpec(
        slug="seedance-2.6-flash-spicy",
        display_name="Seedance 2.6 Flash",
        t2v_path="/v1/seedance-2.6-flash-spicy/text-to-video",
        i2v_path="/v1/seedance-2.6-flash-spicy/image-to-video",
        min_duration=4,
        max_duration=30,
        resolutions=("480p", "720p", "1080p"),
        default_resolution="480p",
        supports_i2v_ratio=False,
        summary="Fast, budget-friendly 2.6 video (480p-1080p, 4-30s, synced audio)",
    ),
    "seedance-2.6-spicy": VideoModelSpec(
        slug="seedance-2.6-spicy",
        display_name="Seedance 2.6",
        t2v_path="/v1/seedance-2.6-spicy/text-to-video",
        i2v_path="/v1/seedance-2.6-spicy/image-to-video",
        min_duration=4,
        max_duration=30,
        resolutions=("720p", "1080p", "4k"),
        default_resolution="720p",
        supports_i2v_ratio=False,
        summary="Flagship unrestricted 2.6 video (720p-4k, 4-30s, synced audio)",
    ),
    "w3.0-spicy": VideoModelSpec(
        slug="w3.0-spicy",
        display_name="Wan 3.0",
        t2v_path="/v1/w3.0-spicy/text-to-video",
        i2v_path="/v1/w3.0-spicy/image-to-video",
        min_duration=2,
        max_duration=30,
        resolutions=("480p", "720p", "1080p"),
        default_resolution="480p",
        supports_i2v_ratio=True,
        summary="Wan 3.0 T2V & I2V (480p-1080p, 2-30s, optional synced audio)",
    ),
    "happywan-unrestricted-spicy": VideoModelSpec(
        slug="happywan-unrestricted-spicy",
        display_name="HappyWan Unrestricted",
        t2v_path="/v1/happywan-unrestricted-spicy/text-to-video",
        i2v_path="/v1/happywan-unrestricted-spicy/image-to-video",
        min_duration=2,
        max_duration=15,
        resolutions=("480p", "720p", "1080p"),
        default_resolution="480p",
        supports_i2v_ratio=True,
        summary="Unrestricted HappyWan video (480p-1080p, 2-15s, native audio)",
    ),
}

IMAGE_MODELS: dict[str, ImageModelSpec] = {
    "seedream-5.5-spicy": ImageModelSpec(
        slug="seedream-5.5-spicy",
        display_name="Seedream 5.5",
        t2i_path="/v1/seedream-5.5-spicy/text-to-image",
        kind="seedream",
        summary="High-detail T2I (1K/1.5K/2K/4K, PNG/JPEG, transparent mode)",
    ),
    "z-image-spicy-pro": ImageModelSpec(
        slug="z-image-spicy-pro",
        display_name="Z-Image Pro",
        t2i_path="/v1/z-image-spicy-pro",
        kind="z-image",
        summary="Fast creative T2I (custom width/height 256-2560px)",
    ),
}

VALID_IMAGE_SIZES = ("1K", "1.5K", "2K", "4K")
VALID_SEEDANCE_RATIOS = ("21:9", "16:9", "4:3", "1:1", "3:4", "9:16", "adaptive")


def _clamp_duration(spec: VideoModelSpec, duration_seconds: int) -> int:
    if duration_seconds == -1 and spec.slug.startswith("seedance-2.6"):
        return -1
    return max(spec.min_duration, min(spec.max_duration, duration_seconds))


def _resolve_resolution(spec: VideoModelSpec, resolution: str | None) -> str:
    if resolution and resolution in spec.resolutions:
        return resolution
    return spec.default_resolution


def build_text_to_video_request(
    model: str,
    prompt: str,
    *,
    duration_seconds: int = 5,
    resolution: str | None = None,
    ratio: str = "16:9",
    generate_audio: bool = True,
) -> tuple[str, dict[str, Any]]:
    """Return `(path, json_body)` for a HotAPI text-to-video submission."""
    spec = VIDEO_MODELS.get(model)
    if spec is None:
        raise ValueError(f"Unknown video model: {model!r}")
    cleaned_prompt = prompt.strip()
    if not cleaned_prompt:
        raise ValueError("Prompt must not be empty")

    payload: dict[str, Any] = {
        "prompt": cleaned_prompt,
        "duration_seconds": _clamp_duration(spec, duration_seconds),
        "resolution": _resolve_resolution(spec, resolution),
        "generate_audio": generate_audio,
    }
    if ratio in VALID_SEEDANCE_RATIOS:
        payload["ratio"] = ratio
    return spec.t2v_path, payload


def build_image_to_video_request(
    model: str,
    image_url: str,
    prompt: str = "",
    *,
    duration_seconds: int = 5,
    resolution: str | None = None,
    ratio: str = "adaptive",
    generate_audio: bool = True,
) -> tuple[str, dict[str, Any]]:
    """Return `(path, json_body)` for a HotAPI image-to-video submission."""
    spec = VIDEO_MODELS.get(model)
    if spec is None:
        raise ValueError(f"Unknown video model: {model!r}")
    cleaned_url = image_url.strip()
    if not cleaned_url:
        raise ValueError("image_url must not be empty")

    payload: dict[str, Any] = {
        "image_url": cleaned_url,
        "duration_seconds": _clamp_duration(spec, duration_seconds),
        "resolution": _resolve_resolution(spec, resolution),
        "generate_audio": generate_audio,
    }
    cleaned_prompt = prompt.strip()
    if cleaned_prompt:
        payload["prompt"] = cleaned_prompt
    if spec.supports_i2v_ratio and ratio in VALID_SEEDANCE_RATIOS:
        payload["ratio"] = ratio
    return spec.i2v_path, payload


def build_text_to_image_request(
    model: str,
    prompt: str,
    *,
    size: str = "2K",
    aspect_ratio: str | None = None,
    width: int = 1024,
    height: int = 1024,
) -> tuple[str, dict[str, Any]]:
    """Return `(path, json_body)` for a HotAPI text-to-image submission."""
    spec = IMAGE_MODELS.get(model)
    if spec is None:
        raise ValueError(f"Unknown image model: {model!r}")
    cleaned_prompt = prompt.strip()
    if not cleaned_prompt:
        raise ValueError("Prompt must not be empty")

    if spec.kind == "seedream":
        payload: dict[str, Any] = {
            "prompt": cleaned_prompt,
            "size": size if size in VALID_IMAGE_SIZES else "2K",
            "output_format": "png",
        }
        if aspect_ratio:
            payload["aspect_ratio"] = aspect_ratio
        return spec.t2i_path, payload

    payload = {
        "prompt": cleaned_prompt,
        "width": max(256, min(2560, width)),
        "height": max(256, min(2560, height)),
    }
    return spec.t2i_path, payload
