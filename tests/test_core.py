import cv2
import numpy as np
import pytest

from nai_watermark_remover.core import invert_blend, locate_best


@pytest.mark.parametrize("alpha,color", [(0.1, 0), (0.16, 70), (0.2, 200)])
def test_inverse_blend_preserves_antialiasing(alpha, color):
    original = np.random.default_rng(42).integers(25, 220, (100, 120, 3), dtype=np.uint8)
    coverage = np.zeros((100, 120), np.float32)
    coverage[20:80, 30:90] = np.linspace(0, 1, 60)[None, :]
    a = alpha * coverage[:, :, None]
    observed = np.rint(original * (1 - a) + a * color).astype(np.uint8)
    restored = invert_blend(observed, coverage, alpha, color)
    assert np.max(np.abs(restored.astype(int) - original.astype(int))) <= 1
    assert np.array_equal(observed[coverage == 0], restored[coverage == 0])


def test_search_returns_best_candidate_even_on_blank_image(profile):
    image = np.full((320, 256, 3), 200, dtype=np.uint8)
    transform, score, _, candidates = locate_best(image, profile.template, profile.metadata)
    assert transform.shape == (2, 3)
    assert len(candidates) == 4
    assert score == max(candidate["correlation"] for candidate in candidates)
    assert score < 0.15


def test_search_returns_low_scoring_map_texture_candidate(profile):
    rng = np.random.default_rng(73)
    image = np.clip(rng.normal(200, 9, (650, 600, 3)), 0, 255).astype(np.uint8)
    for _ in range(60):
        points = rng.integers([0, 0], [600, 650], size=(2, 2))
        cv2.line(image, tuple(points[0]), tuple(points[1]), (60, 75, 80), 1)
    _, score, _, candidates = locate_best(image, profile.template, profile.metadata)
    assert score == max(candidate["correlation"] for candidate in candidates)
    assert score < 0.15


def test_selects_strongest_orientation_not_first_accepted(profile):
    """Two competing text orientations must select the stronger watermark."""
    h, w = 1100, 1000
    observed = np.full((h, w), 220.0, np.float32)
    th, tw = profile.template.shape
    for angle, opacity in [(45, 0.05), (135, 0.14)]:
        c, s = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
        linear = 0.15 * np.array([[c, s], [-s, c]])
        transform = np.column_stack(
            [linear, np.array([470, 520]) - linear @ np.array([tw / 2, th / 2])]
        )
        coverage = cv2.warpAffine(profile.template, transform, (w, h))
        observed *= 1 - opacity * coverage
    image = np.repeat(np.rint(observed).astype(np.uint8)[:, :, None], 3, axis=2)
    _, score, angle, candidates = locate_best(image, profile.template, profile.metadata)
    assert candidates[0]["correlation"] > 0.15
    assert angle == 135
    assert score == max(candidate["correlation"] for candidate in candidates)
