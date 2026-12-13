"""File processing API; numerical work lives in core.py."""

import hashlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable

import cv2
import numpy as np
from PIL import Image, ImageOps

from .core import (
    DEFAULT_MIN_CORRELATION,
    REVIEW_CORRELATION,
    UnreliableBlendError,
    WatermarkMatchError,
    estimate_blend,
    invert_blend,
    locate_best,
    register,
)
from .profiles import Profile, load_profile


@dataclass(frozen=True)
class RemovalResult:
    """Paths to generated artifacts and the same fit record stored in JSON."""

    cleaned: Path
    mask: Path
    preview: Path
    comparison: Path
    fit: Path
    report: dict


def _restore(
    source,
    *,
    profile=None,
    angle=None,
    min_correlation=DEFAULT_MIN_CORRELATION,
    opacity=None,
    color=None,
    force_register=False,
    progress=None,
):
    """Fit and correct one image without writing output files."""
    source = Path(source).expanduser()
    if opacity is not None and (not np.isfinite(opacity) or not 0 < opacity < 0.5):
        raise ValueError("opacity must be finite and strictly between 0 and 0.5.")
    if color is not None and (not np.isfinite(color) or not 0 <= color <= 255):
        raise ValueError("color must be finite and between 0 and 255.")
    if angle is not None and (not np.isfinite(angle) or not -180 <= angle <= 180):
        raise ValueError("angle must be finite and between -180 and 180 degrees.")
    if min_correlation is not None and (
        not np.isfinite(min_correlation) or not 0 < min_correlation <= 1
    ):
        raise ValueError("min_correlation must be finite and in (0, 1].")
    loaded = profile if isinstance(profile, Profile) else load_profile(profile)
    metadata, template = loaded.metadata, loaded.template
    log = progress or (lambda message: None)
    with source.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    with Image.open(source) as opened:
        image = np.array(ImageOps.exif_transpose(opened).convert("RGB"))
        icc = opened.info.get("icc_profile")
    h, w = image.shape[:2]
    if min(h, w) < 32:
        raise ValueError("Image is too small for watermark registration (minimum side: 32 pixels).")
    chosen_angle = metadata["angle_degrees"] if angle is None else angle
    exact = (
        digest == metadata.get("reference_sha256")
        and not force_register
        and chosen_angle == metadata["angle_degrees"]
    )
    score, refinement, candidates = None, None, []
    if exact:
        transform = np.array(metadata["reference_image_to_template"])
        fitted_alpha, fitted_color = metadata["opacity"], metadata["color"]
        log(f"{source.name}: using calibrated reference alignment")
    else:
        log(f"{source.name}: locating watermark")
        transform, score, chosen_angle, candidates = locate_best(
            image,
            template,
            metadata,
            None if angle is None else [angle],
            progress=log,
        )
        log(f"  selected {chosen_angle:g} degrees, correlation {score:.3f}; refining alignment")
        transform, refinement = register(image, template, transform)
        if opacity is not None and color is not None:
            fitted_alpha, fitted_color = opacity, color
        else:
            th, tw = template.shape
            strip = cv2.warpAffine(image, transform, (tw, th))
            try:
                fitted_alpha, fitted_color = estimate_blend(strip, template, metadata["opacity"])
            except UnreliableBlendError as error:
                raise WatermarkMatchError(
                    candidates, reason=str(error), stage="blend", opacity=error.opacity
                ) from error
        # Search scores rank candidates. Only an explicitly requested score floor
        # can reject a candidate here, after refinement and blend fitting.
        if min_correlation is not None and score < min_correlation:
            raise WatermarkMatchError(candidates, min_correlation, opacity=float(fitted_alpha))
    alpha = fitted_alpha if opacity is None else opacity
    watermark_color = fitted_color if color is None else color
    coverage = cv2.warpAffine(template, cv2.invertAffineTransform(transform), (w, h))
    cleaned = invert_blend(image, coverage, alpha, watermark_color)
    outside_unchanged = bool(np.array_equal(cleaned[coverage == 0], image[coverage == 0]))
    if not outside_unchanged:
        raise RuntimeError("Invariant failed: pixels outside watermark changed.")
    from . import __version__

    report = {
        "package_version": __version__,
        "source": str(source.resolve()),
        "source_sha256": digest,
        "size": [w, h],
        "reference_alignment": exact,
        "correlation": score,
        "angle_degrees": float(chosen_angle),
        "angle_candidates": candidates,
        "minimum_correlation": float(min_correlation) if min_correlation is not None else None,
        "low_search_score": score is not None and score < REVIEW_CORRELATION,
        "blend_validation": (
            "calibrated"
            if exact
            else "manual"
            if opacity is not None and color is not None
            else "fitted"
        ),
        "refinement": refinement,
        "image_to_template": transform.tolist(),
        "opacity": float(alpha),
        "color": float(watermark_color),
        "outside_mask_unchanged": outside_unchanged,
        "changed_pixels": int(np.any(image != cleaned, axis=2).sum()),
        "template_sha256": loaded.template_sha256,
        "method": "Inverse alpha compositing in stored RGB values with fractional coverage; no inpainting.",
        "review": "Check faint edge traces and registration on each new scan.",
    }
    return image, cleaned, coverage, transform, report, icc, template


def remove_watermark(
    source: str | Path,
    output_dir: str | Path = "cleaned",
    *,
    profile: Profile | str | Path | None = None,
    angle: float | None = None,
    min_correlation: float | None = DEFAULT_MIN_CORRELATION,
    opacity: float | None = None,
    color: float | None = None,
    force_register: bool = False,
    progress: Callable[[str], None] | None = None,
) -> RemovalResult:
    """Process one scan and return its outputs; refuse to overwrite existing files.

    ``profile=None`` loads the bundled NAI template. With ``angle=None``, search
    the profile angle and its three quarter-turn variants (45, 135, -45, -135
    degrees for the bundled profile). An explicit ``angle`` restricts the search
    to that initial angle above horizontal. ``min_correlation`` is the acceptance
    optional search-score cutoff checked after fitting; by default only fitted
    blend checks can reject a candidate. Supplying both ``opacity`` and ``color``
    bypasses blend estimation, but still registers the template. All saved map
    pixels come from the EXIF-oriented RGB input; only the mask is resampled.
    Expected input/fit errors raise ValueError or OSError.
    """
    source = Path(source).expanduser()
    output_dir = Path(output_dir).expanduser()
    base = output_dir / source.stem
    paths = {
        key: Path(str(base) + suffix)
        for key, suffix in {
            "cleaned": ".cleaned.png",
            "mask": ".mask.png",
            "preview": ".preview.jpg",
            "comparison": ".comparison.jpg",
            "fit": ".fit.json",
        }.items()
    }
    for path in paths.values():
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"{path} exists; choose another output directory.")
    image, cleaned, coverage, transform, report, icc, template = _restore(
        source,
        profile=profile,
        angle=angle,
        min_correlation=min_correlation,
        opacity=opacity,
        color=color,
        force_register=force_register,
        progress=progress,
    )
    alpha, watermark_color = report["opacity"], report["color"]
    log = progress or (lambda message: None)
    output_dir.mkdir(parents=True, exist_ok=True)
    # Stage all encodings before exposing results. Exclusive creation also guards
    # against another process writing an identically named result during fitting.
    with TemporaryDirectory(prefix=".nai-", dir=output_dir) as temporary:
        staged = {key: Path(temporary) / path.name for key, path in paths.items()}
        save_options = {"icc_profile": icc} if icc else {}
        Image.fromarray(cleaned).save(staged["cleaned"], **save_options)
        Image.fromarray(np.uint16(np.rint(coverage * 65535))).save(staged["mask"])
        preview = Image.fromarray(cleaned)
        preview.thumbnail((1400, 1750))
        preview.save(staged["preview"], quality=94, **save_options)
        th, tw = template.shape
        before = cv2.warpAffine(image, transform, (tw, th))
        after = cv2.warpAffine(cleaned, transform, (tw, th))
        comparison = Image.fromarray(np.concatenate([before[:, -1400:], after[:, -1400:]], axis=0))
        comparison.save(staged["comparison"], quality=95, **save_options)
        staged["fit"].write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        created = []
        try:
            for key, destination in paths.items():
                with destination.open("xb") as dst:
                    created.append(destination)
                    with staged[key].open("rb") as src:
                        shutil.copyfileobj(src, dst)
        except BaseException:
            for destination in created:
                destination.unlink(missing_ok=True)
            raise
    log(f"  opacity={alpha:.5f}, color={watermark_color:.2f}; {paths['cleaned']}")
    return RemovalResult(**paths, report=report)
