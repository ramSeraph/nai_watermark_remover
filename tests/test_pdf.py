import json
from io import BytesIO

import numpy as np
import pymupdf
import pytest
from PIL import Image

from nai_watermark_remover import clean_file, load_profile


@pytest.fixture
def scanned_pdf(tmp_path, profile):
    # Use a known reference image so this exercises the real restoration path
    # without a slow registration fit in every format test.
    width, height = 420, 600
    template = np.zeros((height, width), np.float32)
    template[100:500, 100:300] = np.linspace(0, 1, 200)[None, :]
    original = np.full((height, width, 3), [220, 200, 180], np.uint8)
    observed = np.rint(original * (1 - 0.1 * template[:, :, None])).astype(np.uint8)
    buffer = BytesIO()
    Image.fromarray(observed).save(buffer, format="PNG")
    source = tmp_path / "input.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=210, height=300)
        page.insert_image(page.rect, stream=buffer.getvalue())
        page = doc.new_page(width=200, height=250)
        page.insert_text((20, 30), "Metadata to preserve")
        doc.save(source)
    # Hash the extracted image as MuPDF returns it, matching production extraction.
    import hashlib

    with pymupdf.open(source) as doc:
        image = doc.extract_image(doc[0].get_images()[0][0])
    Image.fromarray(np.uint16(np.rint(template * 65535))).save(tmp_path / "template.png")
    metadata = dict(
        profile.metadata,
        reference_size=[width, height],
        opacity=0.1,
        reference_sha256=hashlib.sha256(image["image"]).hexdigest(),
        reference_image_to_template=[[1.0, 0, 0], [0, 1.0, 0]],
    )
    (tmp_path / "profile.json").write_text(json.dumps(metadata))
    return source, load_profile(tmp_path / "profile.json"), original


def test_pdf_preserves_pages_text_geometry_and_corrects_native_scan(scanned_pdf):
    source, profile, original = scanned_pdf
    source_bytes = source.read_bytes()
    result = clean_file(source, profile=profile)
    assert result.outputs == (source.with_name("input.cleaned.pdf"),)
    assert result.report["cleaned_images"] == 1
    with pymupdf.open(source) as before, pymupdf.open(result.outputs[0]) as after:
        assert len(after) == len(before) == 2
        assert [p.rect for p in after] == [p.rect for p in before]
        assert after[1].get_text() == before[1].get_text()
        assert after[1].get_pixmap().samples == before[1].get_pixmap().samples
        data = after.extract_image(after[0].get_images()[0][0])
        actual = np.array(Image.open(BytesIO(data["image"])).convert("RGB"))
        assert actual.shape == original.shape
        assert np.max(np.abs(actual.astype(int) - original.astype(int))) <= 1
    assert source.read_bytes() == source_bytes
    with pytest.raises(FileExistsError):
        clean_file(source, profile=profile)


@pytest.mark.parametrize("extension,fmt", [("png", "PNG"), ("jpg", "JPEG")])
def test_pdf_image_exports_number_all_pages(tmp_path, scanned_pdf, extension, fmt):
    source, profile, _ = scanned_pdf
    result = clean_file(source, tmp_path / f"result.{extension}", dpi=72, profile=profile)
    assert len(result.outputs) == 2
    assert [p.name for p in result.outputs] == [
        f"result.page-001.{extension}",
        f"result.page-002.{extension}",
    ]
    for path, size in zip(result.outputs, [(210, 300), (200, 250)], strict=True):
        with Image.open(path) as im:
            assert im.size == size
            assert im.format == fmt


def test_image_to_pdf_keeps_image_pixels(small_reference):
    source, profile, original, _ = small_reference
    result = clean_file(source, extension="pdf", dpi=72, profile=profile)
    with pymupdf.open(result.outputs[0]) as doc:
        assert len(doc) == 1
        assert doc[0].rect == pymupdf.Rect(0, 0, 160, 120)
        image = doc.extract_image(doc[0].get_images()[0][0])
        actual = np.array(Image.open(BytesIO(image["image"])))
        assert np.max(np.abs(actual.astype(int) - original.astype(int))) <= 1


def test_invalid_pdf_leaves_no_output(tmp_path):
    source = tmp_path / "invalid.pdf"
    source.write_bytes(b"not a PDF")
    with pytest.raises(ValueError, match="Could not read PDF"):
        clean_file(source)
    assert not source.with_name("invalid.cleaned.pdf").exists()


def test_pdf_retains_image_rejected_by_late_blend_fit(tmp_path):
    buffer = BytesIO()
    Image.new("RGB", (320, 320), (210, 200, 190)).save(buffer, format="PNG")
    source = tmp_path / "unwatermarked.pdf"
    with pymupdf.open() as document:
        page = document.new_page(width=160, height=160)
        page.insert_image(page.rect, stream=buffer.getvalue())
        document.save(source)
    result = clean_file(source)
    assert result.report["cleaned_images"] == 0
    record = result.report["pages"][0]["images"][0]
    assert record["status"] == "no-match"
    assert "after fitting" in record["reason"]
    with pymupdf.open(source) as before, pymupdf.open(result.outputs[0]) as after:
        assert before[0].get_pixmap().samples == after[0].get_pixmap().samples


def test_single_page_pdf_export_uses_exact_name(tmp_path, scanned_pdf):
    source, profile, _ = scanned_pdf
    single = tmp_path / "single.pdf"
    with pymupdf.open(source) as document:
        document.delete_page(1)
        document.save(single)
    result = clean_file(single, extension="png", dpi=72, profile=profile)
    assert result.outputs == (tmp_path / "single.cleaned.png",)


def test_pdf_output_collision_is_checked_before_processing(tmp_path, scanned_pdf):
    source, profile, _ = scanned_pdf
    existing = tmp_path / "result.page-002.png"
    existing.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        clean_file(source, tmp_path / "result.png", dpi=72, profile=profile)
    assert existing.read_bytes() == b"existing"
    assert not (tmp_path / "result.page-001.png").exists()
