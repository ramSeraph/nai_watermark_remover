"""Load the bundled antialiased template, including from an installed wheel."""

import json
from dataclasses import dataclass
from hashlib import sha256
from importlib.resources import files
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image


@dataclass(frozen=True)
class Profile:
    """Validated profile metadata and its 16-bit template, normalized to [0, 1]."""

    metadata: dict
    template: np.ndarray
    template_sha256: str


def load_profile(path: str | Path | None = None) -> Profile:
    """Load the bundled NAI profile, or a JSON profile and its adjacent PNG."""
    if path is None:
        root = files("nai_watermark_remover").joinpath("data")
        metadata = json.loads(root.joinpath("profile.json").read_text(encoding="utf-8"))
    else:
        path = Path(path).expanduser()
        metadata = json.loads(path.read_text(encoding="utf-8"))
        root = path.parent
    if not isinstance(metadata, dict) or metadata.get("schema_version") != 1:
        raise ValueError("Profile must be a JSON object with schema_version=1.")
    name = metadata.get("template")
    if not isinstance(name, str) or not name or Path(name).name != name or "\\" in name:
        raise ValueError("Profile template must name an adjacent PNG file.")
    size = metadata.get("reference_size")
    if (
        not isinstance(size, list)
        or len(size) != 2
        or any(type(v) is not int or v <= 0 for v in size)
    ):
        raise ValueError("Profile reference_size must contain two positive integers.")
    for field, low, high in (("opacity", 0, 0.5), ("color", 0, 255), ("angle_degrees", -180, 180)):
        value = metadata.get(field)
        if (
            not isinstance(value, (int, float))
            or not np.isfinite(value)
            or not low <= value <= high
        ):
            raise ValueError(f"Profile {field} must be a finite number in [{low}, {high}].")
    if metadata["opacity"] == 0 or metadata["opacity"] == 0.5:
        raise ValueError("Profile opacity must be strictly between 0 and 0.5.")
    digest = metadata.get("reference_sha256")
    transform = metadata.get("reference_image_to_template")
    if (digest is None) != (transform is None):
        raise ValueError("Reference hash and transform must be provided together or both omitted.")
    if digest is not None:
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(c not in "0123456789abcdef" for c in digest)
        ):
            raise ValueError("Profile reference_sha256 must be a lowercase SHA-256 digest.")
        matrix = np.asarray(transform, dtype=float)
        if (
            matrix.shape != (2, 3)
            or not np.isfinite(matrix).all()
            or abs(np.linalg.det(matrix[:, :2])) < 1e-12
        ):
            raise ValueError("Profile reference transform must be a finite, invertible 2x3 matrix.")
    data = root.joinpath(name).read_bytes()
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.mode not in ("I;16", "I;16B", "I;16L", "I"):
            raise ValueError("Template must be a 16-bit grayscale PNG, not an 8-bit image.")
        array = np.asarray(image, dtype=np.float32)
    if (
        array.ndim != 2
        or min(array.shape) < 16
        or array.max() <= 0
        or array.min() < 0
        or array.max() > 65535
    ):
        raise ValueError(
            "Template must contain nonzero 16-bit coverage and be at least 16x16 pixels."
        )
    template = array / 65535
    template.setflags(write=False)
    return Profile(metadata, template, sha256(data).hexdigest())
