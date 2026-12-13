"""Optional local checks; no original scans are shipped in the distribution."""

import os
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from nai_watermark_remover import remove_watermark
from nai_watermark_remover.core import homogeneous, locate, register


@pytest.mark.parametrize(
    "name,reference",
    [
        ("abhilekh_253k_18E_1913.jpg", True),
        ("abhilekh_253k_41E_1921.jpg", False),
    ],
)
def test_real_scan(tmp_path, name, reference):
    directory = os.environ.get("NAI_TEST_SCANS")
    if not directory or not (Path(directory) / name).exists():
        pytest.skip("Set NAI_TEST_SCANS to a directory containing the reference scans.")
    source = Path(directory) / name
    result = remove_watermark(source, tmp_path / "out")
    assert result.report["reference_alignment"] is reference
    assert 0.08 < result.report["opacity"] < 0.12
    assert result.report["outside_mask_unchanged"]
    with Image.open(source) as before, Image.open(result.cleaned) as after:
        assert before.size == after.size


def test_resized_shifted_real_scan(profile):
    """Retain the original standalone verification of size and placement changes."""
    directory = os.environ.get("NAI_TEST_SCANS")
    name = "abhilekh_253k_18E_1913.jpg"
    if not directory or not (Path(directory) / name).exists():
        pytest.skip("Set NAI_TEST_SCANS to a directory containing the reference scan.")
    with Image.open(Path(directory) / name) as opened:
        original = np.array(opened.convert("RGB"))
    h, w = original.shape[:2]
    resized = cv2.resize(original, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    image = np.full((h // 2 + 100, w // 2 + 120, 3), 245, np.uint8)
    image[37 : 37 + h // 2, 81 : 81 + w // 2] = resized
    known = homogeneous(np.array(profile.metadata["reference_image_to_template"])) @ np.array(
        [[2.0, 0, -162.0], [0, 2.0, -74.0], [0, 0, 1]]
    )
    found, score = locate(image, profile.template, profile.metadata, 45)
    fitted, _ = register(image, profile.template, found)
    points = np.array([[300, 250, 1], [2900, 250, 1], [5500, 250, 1]]).T
    expected_points = np.linalg.inv(known) @ points
    fitted_points = np.linalg.inv(homogeneous(fitted)) @ points
    error = np.linalg.norm(expected_points[:2] - fitted_points[:2], axis=0)
    assert score >= 0.20
    assert error.max() < 3, "Registration drift exceeds three pixels."
