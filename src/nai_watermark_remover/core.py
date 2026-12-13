"""Numerical registration and inverse-compositing routines."""

import cv2
import numpy as np
from scipy.optimize import least_squares, minimize

DEFAULT_MIN_CORRELATION = None
REVIEW_CORRELATION = 0.15


def highpass(a, sigma):
    return a - cv2.GaussianBlur(a, (0, 0), sigma)


def homogeneous(matrix):
    return np.vstack([matrix, [0, 0, 1]])


class WatermarkMatchError(ValueError):
    """A rejected fitted candidate, retaining its search scores for diagnostics."""

    def __init__(
        self, candidates, minimum_correlation=None, *, reason=None, stage="score", opacity=None
    ):
        self.candidates = candidates
        best = max(
            (candidate for candidate in candidates if candidate["correlation"] is not None),
            key=lambda candidate: candidate["correlation"],
        )
        self.angle = best["angle_degrees"]
        self.correlation = best["correlation"]
        self.minimum_correlation = minimum_correlation
        self.stage = stage
        self.opacity = opacity
        detail = reason or (
            f"best correlation {self.correlation:.3f} at {self.angle:g} degrees; "
            f"minimum {minimum_correlation:.3f}"
        )
        super().__init__(
            f"No confident watermark match after fitting ({detail}); no image written."
        )


class UnreliableBlendError(ValueError):
    """The fitted blend does not provide credible watermark opacity."""

    def __init__(self, opacity):
        self.opacity = float(opacity)
        super().__init__(f"Unreliable opacity estimate ({opacity:.3f})")


def locate_best(image, template, profile, angles=None, *, progress=None):
    """Return the strongest candidate for refinement, regardless of search score."""
    if angles is None:
        base = profile["angle_degrees"]
        angles = [(base + offset + 180) % 360 - 180 for offset in (0, 90, -90, 180)]
    candidates = []
    best = None
    for angle in angles:
        transform, score = _locate_at_angle(image, template, profile, angle)
        candidates.append({"angle_degrees": float(angle), "correlation": score})
        if progress:
            detail = f"correlation {score:.3f}" if score is not None else "template does not fit"
            progress(f"  angle {angle:g}: {detail}")
        if score is not None and (best is None or score > best[1]):
            best = transform, score, float(angle)
    if best is None:
        raise ValueError("Image is too small for the template search.")
    return *best, candidates


def locate(image, template, profile, angle):
    """Search one explicit orientation; return its transform and confidence."""
    transform, score, _, _ = locate_best(image, template, profile, [angle])
    return transform, score


def _locate_at_angle(image, template, profile, angle):
    """Search position and scale, returning even a low-confidence candidate."""
    h, w = image.shape[:2]
    th, tw = template.shape
    preview_scale = min(1.0, 1600 / max(w, h))
    small = cv2.resize(
        image[:, :, 0], None, fx=preview_scale, fy=preview_scale, interpolation=cv2.INTER_AREA
    ).astype(np.float32)
    sh, sw = small.shape
    radians = np.deg2rad(angle)
    c, s = np.cos(radians), np.sin(radians)
    rw = int(np.ceil(abs(c) * sw + abs(s) * sh))
    rh = int(np.ceil(abs(s) * sw + abs(c) * sh))
    rotation = np.array(
        [[c, -s, rw / 2 - c * sw / 2 + s * sh / 2], [s, c, rh / 2 - s * sw / 2 - c * sh / 2]]
    )
    rotated = cv2.warpAffine(small, rotation, (rw, rh))
    valid = cv2.warpAffine(np.ones_like(small), rotation, (rw, rh))
    valid = cv2.erode(valid, np.ones((31, 31), np.uint8)) > 0.99
    target = -highpass(cv2.GaussianBlur(rotated, (0, 0), 0.7), 4)
    target[~valid] = 0
    reference_w, reference_h = profile["reference_size"]
    seeds = (
        np.array(
            [w / reference_w, h / reference_h, np.hypot(w, h) / np.hypot(reference_w, reference_h)]
        )
        * preview_scale
    )
    best = (-1.0, None, None)

    def search(scales):
        nonlocal best
        for scale in scales:
            width, height = int(round(tw * scale)), int(round(th * scale))
            if width >= rw or height >= rh or height < 12:
                continue
            t = cv2.resize(template, (width, height), interpolation=cv2.INTER_AREA)
            t = highpass(cv2.GaussianBlur(t, (0, 0), 0.7), 4)
            result = cv2.matchTemplate(target, t, cv2.TM_CCOEFF_NORMED)
            _, score, _, xy = cv2.minMaxLoc(result)
            if score > best[0]:
                best = (score, float(scale), xy)

    search(
        sorted(set(float(seed * factor) for seed in seeds for factor in np.linspace(0.8, 1.2, 21)))
    )
    if best[1] is None:
        return None, None
    search(best[1] * np.linspace(0.98, 1.02, 21))
    score, scale, (x, y) = best
    # Original image -> canonical horizontal template coordinates.
    original_to_rotated = homogeneous(rotation) @ np.diag([preview_scale, preview_scale, 1])
    rotated_to_template = np.array(
        [[1 / scale, 0, -x / scale], [0, 1 / scale, -y / scale], [0, 0, 1]]
    )
    return (rotated_to_template @ original_to_rotated)[:2], float(score)


def register(image, template, source_to_strip):
    """Refine translation, x/y scale and angle without changing source pixels."""
    th, tw = template.shape
    strip = cv2.warpAffine(image, source_to_strip, (tw, th)).astype(np.float32)
    p = np.zeros(5)

    def matrix(p):
        tx, ty, sx, sy, angle = p
        linear = np.array([[1 + sx / 1000, -angle / 1000], [angle / 1000, 1 + sy / 1000]])
        offset = np.array([tw / 2 + tx, th / 2 + ty]) - linear @ np.array([tw / 2, th / 2])
        return np.column_stack([linear, offset])

    for down, sigma in [(4, 4), (2, 5), (1, 6)]:
        width, height = tw // down, th // down
        red = cv2.resize(strip[:, :, 0], (width, height), interpolation=cv2.INTER_AREA)
        target = -highpass(cv2.GaussianBlur(red, (0, 0), 0.6), sigma)
        target = np.clip(target, -12, 12)

        def loss(p):
            mask = cv2.warpAffine(template, matrix(p) / down, (width, height))
            edge = highpass(cv2.GaussianBlur(mask, (0, 0), 0.6), sigma)
            # Score the complete strip. A moving edge-only region can reduce its
            # loss by slipping away from the actual letters into map texture.
            return float(-np.sum(target * edge) / np.sqrt(np.sum(edge * edge) + 1e-10))

        fit = minimize(
            loss,
            p,
            method="Powell",
            bounds=[(-15, 15), (-15, 15), (-8, 8), (-30, 30), (-2, 2)],
            options={"maxiter": 20, "xtol": 0.01, "ftol": 1e-6},
        )
        p = fit.x
    adjusted = cv2.invertAffineTransform(matrix(p))
    return (homogeneous(adjusted) @ homogeneous(source_to_strip))[:2], p.tolist()


def estimate_blend(strip, mask, initial_alpha):
    """Robustly regress edge contrast, keeping scan noise out of the predictor."""
    image = strip.astype(np.float32)
    smoothed = cv2.GaussianBlur(image, (0, 0), 2)
    m = cv2.GaussianBlur(mask, (0, 0), 2)
    edge = highpass(m, 12)
    region = np.abs(edge) > 0.05
    target = -highpass(smoothed, 12)[region].ravel()[::4]
    edge_samples = np.repeat(edge[region], 3)[::4]
    alpha, color = initial_alpha, 0.0
    for _ in range(3):
        background = cv2.GaussianBlur(
            (image - alpha * mask[:, :, None] * color) / (1 - alpha * mask[:, :, None]), (0, 0), 16
        )
        predictor = highpass(m[:, :, None] * background, 12)[region].ravel()[::4]
        fit = least_squares(
            lambda z: target - z[0] * (predictor - z[1] * edge_samples),
            [alpha, max(0.01, color)],
            bounds=([0.001, 0], [0.5, 180]),
            loss="soft_l1",
            f_scale=2,
            diff_step=0.01,
        )
        alpha, color = fit.x
    if not 0.02 < alpha < 0.35:
        raise UnreliableBlendError(alpha)
    return float(alpha), float(color)


def invert_blend(image, coverage, alpha, color):
    """Work on original pixels, in strips to bound memory; never resample the map."""
    result = image.copy()
    for y in range(0, image.shape[0], 256):
        m = alpha * coverage[y : y + 256, :, None]
        corrected = (image[y : y + 256].astype(np.float32) - m * color) / (1 - m)
        result[y : y + 256] = np.clip(np.rint(corrected), 0, 255).astype(np.uint8)
    return result
