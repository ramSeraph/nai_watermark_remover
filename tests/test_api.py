import json

import cv2
import numpy as np
import pytest
from PIL import Image

from nai_watermark_remover import remove_watermark
from nai_watermark_remover.core import WatermarkMatchError, homogeneous


def test_reference_outputs_and_no_overwrite(tmp_path, small_reference):
    source, profile, original, observed = small_reference
    source_bytes = source.read_bytes()
    result = remove_watermark(source, tmp_path / "out", profile=profile)
    actual = np.array(Image.open(result.cleaned))
    assert np.max(np.abs(actual.astype(int) - original.astype(int))) <= 1
    assert np.array_equal(actual[profile.template == 0], observed[profile.template == 0])
    assert result.report["outside_mask_unchanged"]
    assert result.report["minimum_correlation"] is None
    assert result.report["reference_alignment"]
    assert json.loads(result.fit.read_text()) == result.report
    for path in (result.cleaned, result.mask, result.preview, result.comparison, result.fit):
        assert path.exists()
    with pytest.raises(FileExistsError):
        remove_watermark(source, tmp_path / "out", profile=profile)
    assert source.read_bytes() == source_bytes


@pytest.mark.parametrize(
    "options",
    [
        {"opacity": 0},
        {"opacity": float("nan")},
        {"color": 256},
        {"angle": float("inf")},
        {"min_correlation": 0},
        {"min_correlation": 1.01},
        {"min_correlation": float("nan")},
    ],
)
def test_invalid_parameters_fail_without_writes(tmp_path, small_reference, options):
    source, profile, _, _ = small_reference
    with pytest.raises(ValueError):
        remove_watermark(source, tmp_path / "out", profile=profile, **options)
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    "angle,explicit", [(45, False), (135, False), (-45, False), (-135, False), (135, True)]
)
def test_synthetic_registration_and_restoration(tmp_path, profile, angle, explicit):
    """A known watermark on an independent background tests the complete pipeline."""
    h, w = 1100, 1000
    yy, xx = np.mgrid[:h, :w]
    background = 210 + 7 * np.sin(xx / 120) + 4 * np.cos(yy / 190)
    original = np.stack([background + 10, background - 6, background - 28], axis=2)
    original += np.random.default_rng(12).normal(0, 0.7, original.shape)
    original = np.clip(np.rint(original), 0, 255).astype(np.uint8)
    # Include real-looking thin lines crossing the watermark.
    cv2.line(original, (100, 300), (900, 700), (90, 85, 70), 1)
    cv2.line(original, (300, 100), (500, 900), (100, 90, 75), 1)
    th, tw = profile.template.shape
    c, s = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
    linear = 0.15 * np.array([[c, s], [-s, c]])
    transform = np.column_stack(
        [linear, np.array([470, 520]) - linear @ np.array([tw / 2, th / 2])]
    )
    coverage = cv2.warpAffine(profile.template, transform, (w, h))
    observed = np.rint(original * (1 - 0.1 * coverage[:, :, None])).astype(np.uint8)
    source = tmp_path / "synthetic.png"
    Image.fromarray(observed).save(source)
    options = {"angle": angle} if explicit else {}
    result = remove_watermark(source, tmp_path / "out", profile=profile, **options)
    assert result.report["angle_degrees"] == angle
    assert [c["angle_degrees"] for c in result.report["angle_candidates"]] == (
        [angle] if explicit else [45, 135, -45, -135]
    )
    estimated = np.linalg.inv(homogeneous(np.array(result.report["image_to_template"])))
    points = np.array([[300, 250, 1], [2900, 250, 1], [5500, 250, 1]]).T
    error = np.linalg.norm((estimated @ points - homogeneous(transform) @ points)[:2], axis=0)
    assert error.max() < 1.5
    assert abs(result.report["opacity"] - 0.1) < 0.015
    corrected = np.array(Image.open(result.cleaned))
    region = coverage > 0.05
    before_error = np.mean(np.abs(observed[region].astype(float) - original[region]))
    after_error = np.mean(np.abs(corrected[region].astype(float) - original[region]))
    assert after_error < before_error * 0.2
    assert result.report["outside_mask_unchanged"]
    if explicit:
        with pytest.raises(WatermarkMatchError) as caught:
            remove_watermark(
                source, tmp_path / "strict", profile=profile, angle=angle, min_correlation=1.0
            )
        assert caught.value.stage == "score"
        assert abs(caught.value.opacity - 0.1) < 0.015
        assert not (tmp_path / "strict").exists()


@pytest.mark.parametrize("texture", [False, True])
def test_nonwatermarked_scan_rejected_after_fitting(tmp_path, profile, texture):
    image = np.full((650, 600, 3), 200, np.uint8)
    if texture:
        rng = np.random.default_rng(73)
        image = np.clip(rng.normal(200, 9, image.shape), 0, 255).astype(np.uint8)
        for _ in range(60):
            points = rng.integers([0, 0], [600, 650], size=(2, 2))
            cv2.line(image, tuple(points[0]), tuple(points[1]), (60, 75, 80), 1)
    source = tmp_path / "no-watermark.png"
    Image.fromarray(image).save(source)
    with pytest.raises(WatermarkMatchError) as caught:
        remove_watermark(source, tmp_path / "out", profile=profile)
    assert caught.value.stage == "blend"
    assert caught.value.opacity < 0.02
    assert len(caught.value.candidates) == 4
    assert not (tmp_path / "out").exists()
