import hashlib
import json

import cv2
import numpy as np
import pytest
from PIL import Image

from nai_watermark_remover import load_profile


@pytest.fixture(scope="session", autouse=True)
def limit_threads():
    previous = cv2.getNumThreads()
    cv2.setNumThreads(4)
    yield
    cv2.setNumThreads(previous)


@pytest.fixture(scope="session")
def profile():
    return load_profile()


@pytest.fixture
def small_reference(tmp_path, profile):
    """A known image with partial coverage and a recorded exact alignment."""
    source = tmp_path / "input.png"
    original = np.full((120, 160, 3), [220, 195, 170], np.uint8)
    template = np.zeros((120, 160), np.float32)
    template[20:100, 30:130] = np.linspace(0, 1, 100)[None, :]
    observed = np.rint(original * (1 - 0.1 * template[:, :, None])).astype(np.uint8)
    Image.fromarray(observed).save(source)
    Image.fromarray(np.uint16(np.rint(template * 65535))).save(tmp_path / "template.png")
    metadata = dict(
        profile.metadata,
        reference_size=[160, 120],
        opacity=0.1,
        reference_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        reference_image_to_template=[[1.0, 0, 0], [0, 1.0, 0]],
    )
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(metadata))
    return source, load_profile(path), original, observed
