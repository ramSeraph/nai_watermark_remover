import numpy as np
import pytest
from PIL import Image

from nai_watermark_remover import clean_file
from nai_watermark_remover.cli import main


def test_default_file_output_has_no_sidecars(small_reference):
    source, profile, original, _ = small_reference
    before = set(source.parent.iterdir())
    result = clean_file(source, profile=profile)
    assert result.outputs == (source.with_name("input.cleaned.png"),)
    assert set(source.parent.iterdir()) - before == set(result.outputs)
    actual = np.array(Image.open(result.outputs[0]))
    assert np.max(np.abs(actual.astype(int) - original.astype(int))) <= 1
    with pytest.raises(FileExistsError):
        clean_file(source, profile=profile)


@pytest.mark.parametrize(
    "extension,fmt",
    [("png", "PNG"), (".jpg", "JPEG"), ("jpeg", "JPEG"), ("tif", "TIFF"), ("webp", "WEBP")],
)
def test_extension_selects_actual_encoding(tmp_path, small_reference, extension, fmt):
    source, profile, _, _ = small_reference
    result = clean_file(
        source, tmp_path / "nested/result.wrong", extension=extension, profile=profile
    )
    expected = tmp_path / ("nested/result." + extension.lstrip("."))
    assert result.outputs == (expected,)
    with Image.open(expected) as image:
        assert image.format == fmt
        assert image.size == (160, 120)


def test_same_input_and_invalid_extension_are_rejected(small_reference):
    source, profile, _, _ = small_reference
    original = source.read_bytes()
    with pytest.raises(ValueError, match="different"):
        clean_file(source, source, profile=profile)
    with pytest.raises(ValueError, match="Unsupported"):
        clean_file(source, extension="exe", profile=profile)
    assert source.read_bytes() == original


def test_clean_cli_default_and_explicit_output(tmp_path, small_reference):
    source, _, _, _ = small_reference
    profile = source.parent / "profile.json"
    assert main(["clean", str(source), "--profile", str(profile)]) == 0
    assert source.with_name("input.cleaned.png").exists()
    assert (
        main(
            [
                "clean",
                str(source),
                str(tmp_path / "result.png"),
                "--ext",
                "jpg",
                "--profile",
                str(profile),
            ]
        )
        == 0
    )
    assert (tmp_path / "result.jpg").exists()


def test_clean_cli_bad_extension_is_failure(small_reference):
    source, _, _, _ = small_reference
    assert main(["clean", str(source), "--ext", "bad"]) == 1
