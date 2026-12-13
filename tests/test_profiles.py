import json

import numpy as np
import pytest
from PIL import Image

from nai_watermark_remover import load_profile


def test_bundled_profile(profile):
    assert profile.template.shape == (500, 5800)
    assert profile.template.dtype == np.float32
    assert profile.template.min() == 0
    assert profile.template.max() == 1
    assert np.any((profile.template > 0) & (profile.template < 1))
    assert len(profile.template_sha256) == 64


@pytest.mark.parametrize(
    "field,value",
    [
        ("schema_version", 2),
        ("reference_size", [0, 10]),
        ("opacity", float("nan")),
        ("template", "../template.png"),
        ("reference_image_to_template", [[0, 0, 0], [0, 0, 0]]),
    ],
)
def test_invalid_profiles_are_rejected(tmp_path, profile, field, value):
    metadata = dict(profile.metadata, **{field: value})
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(metadata))
    with pytest.raises(ValueError):
        load_profile(path)


def test_custom_template_must_be_sixteen_bit(tmp_path, profile):
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(profile.metadata))
    Image.new("L", (20, 20), 255).save(tmp_path / "template.png")
    with pytest.raises(ValueError, match="16-bit"):
        load_profile(path)
