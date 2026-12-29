"""Unit tests for verified HotAPI model payload builders."""

from __future__ import annotations

import pytest

from bot.models import (
    IMAGE_MODELS,
    VIDEO_MODELS,
    build_image_to_video_request,
    build_text_to_image_request,
    build_text_to_video_request,
    get_image_model_by_short_id,
    get_video_model_by_short_id,
)


def test_seedance_flash_t2v_payload() -> None:
    path, payload = build_text_to_video_request(
        "seedance-2.6-flash-spicy",
        "neon harbor at dusk",
        duration_seconds=5,
        resolution="480p",
        ratio="16:9",
        generate_audio=True,
    )
    assert path == "/v1/seedance-2.6-flash-spicy/text-to-video"
    assert payload == {
        "prompt": "neon harbor at dusk",
        "duration_seconds": 5,
        "resolution": "480p",
        "ratio": "16:9",
        "generate_audio": True,
    }


def test_seedance_26_falls_back_from_480p_to_720p() -> None:
    path, payload = build_text_to_video_request(
        "seedance-2.6-spicy",
        "mountain ridge at sunrise",
        duration_seconds=2,  # clamped to min 4
        resolution="480p",  # unsupported on seedance-2.6-spicy
    )
    assert path == "/v1/seedance-2.6-spicy/text-to-video"
    assert payload["resolution"] == "720p"
    assert payload["duration_seconds"] == 4


def test_seedance_i2v_omits_ratio() -> None:
    path, payload = build_image_to_video_request(
        "seedance-2.6-flash-spicy",
        "https://cdn.example.com/start.jpg",
        "gentle camera push-in",
        duration_seconds=6,
        ratio="9:16",
    )
    assert path == "/v1/seedance-2.6-flash-spicy/image-to-video"
    assert payload["image_url"] == "https://cdn.example.com/start.jpg"
    assert "ratio" not in payload


def test_w30_and_happywan_specs_and_clamping() -> None:
    w_path, w_payload = build_image_to_video_request(
        "w3.0-spicy",
        "https://cdn.example.com/frame.png",
        duration_seconds=-1,  # Wan 3.0 does not support auto duration -> clamped to min 2
        resolution="720p",
        ratio="21:9",  # unsupported on w3.0-spicy -> omitted
    )
    assert w_path == "/v1/w3.0-spicy/image-to-video"
    assert w_payload["duration_seconds"] == 2
    assert w_payload["resolution"] == "720p"
    assert "ratio" not in w_payload

    h_path, h_payload = build_text_to_video_request(
        "happywan-spicy",
        "rain on glass",
        duration_seconds=60,  # clamped to max 45
        resolution="1080p",
        ratio="16:9",
    )
    assert h_path == "/v1/happywan-spicy/text-to-video"
    assert h_payload["duration_seconds"] == 45
    assert h_payload["resolution"] == "1080p"
    assert h_payload["ratio"] == "16:9"

    _, h_auto = build_text_to_video_request("happywan-spicy", "waves", duration_seconds=-1)
    assert h_auto["duration_seconds"] == -1


def test_short_id_lookups_are_unique() -> None:
    for spec in VIDEO_MODELS.values():
        assert get_video_model_by_short_id(spec.short_id) == spec
    for spec in IMAGE_MODELS.values():
        assert get_image_model_by_short_id(spec.short_id) == spec


def test_t2i_builders_match_live_paths() -> None:
    sr_path, sr_payload = build_text_to_image_request(
        "seedream-5.5-spicy",
        "minimalist glass studio",
        size="4K",
        aspect_ratio="16:9",
    )
    assert sr_path == "/v1/seedream-5.5-spicy/text-to-image"
    assert sr_payload == {
        "prompt": "minimalist glass studio",
        "size": "4K",
        "output_format": "png",
        "aspect_ratio": "16:9",
    }

    z_path, z_payload = build_text_to_image_request(
        "z-image-spicy-pro",
        "editorial portrait",
        width=1024,
        height=1536,
    )
    assert z_path == "/v1/z-image-spicy-pro"
    assert z_payload == {"prompt": "editorial portrait", "width": 1024, "height": 1536}


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="Unknown video model"):
        build_text_to_video_request("does-not-exist", "test")
    with pytest.raises(ValueError, match="Prompt must not be empty"):
        build_text_to_image_request("seedream-5.5-spicy", "   ")
