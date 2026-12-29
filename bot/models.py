"""Verified HotAPI model catalog and request-payload builders.

All REST paths and JSON request schemas mirror HotAPI's live OpenAPI 3.1.0 spec
at https://api.hotapi.ai/docs/json.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

DEFAULT_VIDEO_MODEL = "seedance-2.6-flash-spicy"
DEFAULT_IMAGE_MODEL = "seedream-5.5-spicy"

VALID_SEEDANCE_RATIOS: tuple[str, ...] = ("21:9", "16:9", "4:3", "1:1", "3:4", "9:16", "adaptive")
VALID_WAN_RATIOS: tuple[str, ...] = ("adaptive", "16:9", "4:3", "1:1", "3:4", "9:16")
VALID_IMAGE_SIZES: tuple[str, ...] = ("1K", "1.5K", "2K", "4K")
VALID_IMAGE_ASPECT_RATIOS: tuple[str, ...] = (
    "1:1",
    "4:3",
    "3:4",
    "16:9",
    "9:16",
    "3:2",
    "2:3",
    "21:9",
)


@dataclass(frozen=True, slots=True)
class VideoModelSpec:
    slug: str
    short_id: str
    display_name: str
    t2v_path: str
    i2v_path: str
    min_duration: int
    max_duration: int
    resolutions: tuple[str, ...]
    default_resolution: str
    ratios: tuple[str, ...]
    supports_i2v_ratio: bool
    supports_auto_duration: bool
    summary_key: str
    duration_presets: tuple[int, ...] = (5, 10, 15)


@dataclass(frozen=True, slots=True)
class ImageModelSpec:
    slug: str
    short_id: str
    display_name: str
    t2i_path: str
    kind: str  # "seedream" | "z-image"
    summary_key: str


VIDEO_MODELS: dict[str, VideoModelSpec] = {
    "seedance-2.6-flash-spicy": VideoModelSpec(
        slug="seedance-2.6-flash-spicy",
        short_id="sd26f",
        display_name="Seedance 2.6 Flash",
        t2v_path="/v1/seedance-2.6-flash-spicy/text-to-video",
        i2v_path="/v1/seedance-2.6-flash-spicy/image-to-video",
        min_duration=4,
        max_duration=30,
        resolutions=("480p", "720p", "1080p"),
        default_resolution="480p",
        ratios=VALID_SEEDANCE_RATIOS,
        supports_i2v_ratio=False,
        supports_auto_duration=True,
        summary_key="model_summary_seedance_26_flash",
        duration_presets=(5, 10, 15, -1),
    ),
    "seedance-2.6-spicy": VideoModelSpec(
        slug="seedance-2.6-spicy",
        short_id="sd26",
        display_name="Seedance 2.6",
        t2v_path="/v1/seedance-2.6-spicy/text-to-video",
        i2v_path="/v1/seedance-2.6-spicy/image-to-video",
        min_duration=4,
        max_duration=30,
        resolutions=("720p", "1080p", "4k"),
        default_resolution="720p",
        ratios=VALID_SEEDANCE_RATIOS,
        supports_i2v_ratio=False,
        supports_auto_duration=True,
        summary_key="model_summary_seedance_26",
        duration_presets=(5, 10, 15, -1),
    ),
    "w3.0-spicy": VideoModelSpec(
        slug="w3.0-spicy",
        short_id="w30",
        display_name="Wan 3.0",
        t2v_path="/v1/w3.0-spicy/text-to-video",
        i2v_path="/v1/w3.0-spicy/image-to-video",
        min_duration=2,
        max_duration=30,
        resolutions=("480p", "720p", "1080p"),
        default_resolution="480p",
        ratios=VALID_WAN_RATIOS,
        supports_i2v_ratio=True,
        supports_auto_duration=False,
        summary_key="model_summary_w30",
        duration_presets=(5, 10, 15),
    ),
    "happywan-spicy": VideoModelSpec(
        slug="happywan-spicy",
        short_id="hw",
        display_name="HappyWan",
        t2v_path="/v1/happywan-spicy/text-to-video",
        i2v_path="/v1/happywan-spicy/image-to-video",
        min_duration=2,
        max_duration=45,
        resolutions=("480p", "720p", "1080p"),
        default_resolution="480p",
        ratios=VALID_SEEDANCE_RATIOS,
        supports_i2v_ratio=True,
        supports_auto_duration=True,
        summary_key="model_summary_happywan",
        duration_presets=(5, 10, 15, -1),
    ),
}

IMAGE_MODELS: dict[str, ImageModelSpec] = {
    "seedream-5.5-spicy": ImageModelSpec(
        slug="seedream-5.5-spicy",
        short_id="sr55",
        display_name="Seedream 5.5",
        t2i_path="/v1/seedream-5.5-spicy/text-to-image",
        kind="seedream",
        summary_key="model_summary_seedream_55",
    ),
    "z-image-spicy-pro": ImageModelSpec(
        slug="z-image-spicy-pro",
        short_id="zip",
        display_name="Z-Image Pro",
        t2i_path="/v1/z-image-spicy-pro",
        kind="z-image",
        summary_key="model_summary_z_image_pro",
    ),
}

_VIDEO_BY_SHORT_ID: dict[str, VideoModelSpec] = {
    spec.short_id: spec for spec in VIDEO_MODELS.values()
}
_IMAGE_BY_SHORT_ID: dict[str, ImageModelSpec] = {
    spec.short_id: spec for spec in IMAGE_MODELS.values()
}


def get_video_model_by_short_id(short_id: str) -> VideoModelSpec | None:
    return _VIDEO_BY_SHORT_ID.get(short_id)


def get_image_model_by_short_id(short_id: str) -> ImageModelSpec | None:
    return _IMAGE_BY_SHORT_ID.get(short_id)


def model_display_name(slug: str) -> str:
    if slug in VIDEO_MODELS:
        return VIDEO_MODELS[slug].display_name
    if slug in IMAGE_MODELS:
        return IMAGE_MODELS[slug].display_name
    return slug


def _clamp_duration(spec: VideoModelSpec, duration_seconds: int) -> int:
    if duration_seconds == -1 and spec.supports_auto_duration:
        return -1
    if duration_seconds == -1:
        return spec.min_duration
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
    if ratio in spec.ratios:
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
    if spec.supports_i2v_ratio and ratio in spec.ratios:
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
        if aspect_ratio in VALID_IMAGE_ASPECT_RATIOS:
            payload["aspect_ratio"] = aspect_ratio
        return spec.t2i_path, payload

    payload = {
        "prompt": cleaned_prompt,
        "width": max(256, min(2560, width)),
        "height": max(256, min(2560, height)),
    }
    return spec.t2i_path, payload
