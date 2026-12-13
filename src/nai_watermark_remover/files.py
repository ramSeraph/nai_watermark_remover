"""Single-file image/PDF workflow, with explicit output names and formats."""

import shutil
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .api import _restore

FORMATS = {
    "png": "PNG",
    "jpg": "JPEG",
    "jpeg": "JPEG",
    "tif": "TIFF",
    "tiff": "TIFF",
    "webp": "WEBP",
    "pdf": "PDF",
}


@dataclass(frozen=True)
class CleanResult:
    """The written image/PDF paths and an in-memory processing report."""

    outputs: tuple[Path, ...]
    report: dict


def output_path(source, output=None, extension=None):
    source = Path(source).expanduser()
    destination = (
        Path(output).expanduser()
        if output is not None
        else source.with_name(source.stem + ".cleaned" + (source.suffix or ".png"))
    )
    if extension is not None:
        suffix = extension.lstrip(".").lower()
        if suffix not in FORMATS:
            raise ValueError(
                "Unsupported extension; choose png, jpg, jpeg, tif, tiff, webp or pdf."
            )
        destination = destination.with_suffix("." + suffix)
    elif not destination.suffix:
        destination = destination.with_suffix(source.suffix or ".png")
    if destination.suffix.lower().lstrip(".") not in FORMATS:
        raise ValueError("Unsupported output extension; use --ext png, jpg, tif, webp or pdf.")
    if destination.resolve() == source.resolve():
        raise ValueError("Output must be different from the input file.")
    return destination


def check_outputs(paths):
    for path in paths:
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"{path} exists; choose another output filename.")


def publish(staged, destinations):
    """Commit completed encodings without clobbering existing files."""
    created = []
    try:
        for src, dst in zip(staged, destinations, strict=True):
            with dst.open("xb") as target:
                created.append(dst)
                with src.open("rb") as incoming:
                    shutil.copyfileobj(incoming, target)
    except BaseException:
        for dst in created:
            dst.unlink(missing_ok=True)
        raise


def save_image(image, destination, icc=None):
    fmt = FORMATS[destination.suffix.lower().lstrip(".")]
    options = {"icc_profile": icc} if icc else {}
    if fmt == "JPEG":
        options.update(quality=95, subsampling=0)
    elif fmt == "WEBP":
        options.update(lossless=True)
    elif fmt == "TIFF":
        options.update(compression="tiff_deflate")
    image.save(destination, format=fmt, **options)


def clean_file(source, output=None, *, extension=None, dpi=300, **options) -> CleanResult:
    """Write only the corrected image/PDF, or one numbered image per PDF page.

    With no output name, write beside the input as ``name.cleaned.ext``. ``extension``
    replaces the output suffix. PDF image exports render at ``dpi``; PDF-to-PDF
    keeps embedded scan resolution and page geometry. Fitting options are the same
    as ``remove_watermark``. Existing output files are never overwritten.
    """
    source = Path(source).expanduser()
    destination = output_path(source, output, extension)
    if not np.isfinite(dpi) or dpi <= 0:
        raise ValueError("dpi must be a finite positive number.")
    if source.suffix.lower() == ".pdf":
        from .pdf import clean_pdf

        return clean_pdf(source, destination, dpi=dpi, **options)
    check_outputs([destination])
    _, corrected, _, _, report, icc, _ = _restore(source, **options)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fmt = FORMATS[destination.suffix.lower().lstrip(".")]
    with TemporaryDirectory(prefix=".nai-", dir=destination.parent) as temporary:
        staged = Path(temporary) / destination.name
        image = Image.fromarray(corrected)
        if fmt == "PDF":
            from .pdf import image_to_pdf

            image_to_pdf(image, staged, dpi)
        else:
            save_image(image, staged, icc)
        publish([staged], [destination])
    report.update(
        output_format=fmt,
        lossless_output=fmt != "JPEG",
        outside_mask_unchanged_before_encoding=report["outside_mask_unchanged"],
    )
    if options.get("progress"):
        options["progress"](f"  wrote {destination}")
    return CleanResult((destination,), report)
