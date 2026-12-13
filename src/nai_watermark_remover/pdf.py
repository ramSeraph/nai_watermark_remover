"""MuPDF-backed scan replacement and page export; no OCR or page flattening for PDFs."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
from PIL import Image

from .api import _restore
from .files import CleanResult, check_outputs, publish, save_image
from .profiles import Profile, load_profile


def image_to_pdf(image, destination, dpi):
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    with pymupdf.open() as document:
        page = document.new_page(width=image.width * 72 / dpi, height=image.height * 72 / dpi)
        page.insert_image(page.rect, stream=buffer.getvalue())
        document.save(destination, garbage=4, deflate=True)


def clean_pdf(source, destination, *, dpi=300, profile=None, progress=None, **options):
    """Correct matching embedded raster scans; preserve text and nonmatching images."""
    loaded = profile if isinstance(profile, Profile) else load_profile(profile)
    log = progress or (lambda message: None)
    reports, handled = [], {}
    try:
        document = pymupdf.open(source)
    except (pymupdf.FileDataError, pymupdf.EmptyFileError) as error:
        raise ValueError(f"Could not read PDF: {error}") from error
    with document:
        if document.needs_pass:
            raise ValueError("PDF needs an opening password; provide an unlocked copy.")
        if document.page_count == 0:
            raise ValueError("PDF contains no pages.")
        as_pdf = destination.suffix.lower() == ".pdf"
        outputs = (
            [destination]
            if as_pdf or document.page_count == 1
            else [
                destination.with_name(f"{destination.stem}.page-{i:03d}{destination.suffix}")
                for i in range(1, document.page_count + 1)
            ]
        )
        check_outputs(outputs)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".nai-", dir=destination.parent) as temporary:
            temporary = Path(temporary)
            for page_number in range(document.page_count):
                page = document[page_number]
                page_report = {"page": page_number + 1, "images": []}
                # Image xrefs can occur inside nested form XObjects or on multiple pages.
                for info in page.get_images(full=True):
                    xref, mask_xref, width, height = info[:4]
                    if xref in handled:
                        page_report["images"].append(dict(handled[xref], reused=True))
                        continue
                    result = {"xref": xref, "size": [width, height]}
                    if min(width, height) < 256 or mask_xref:
                        result["status"] = "skipped-small-or-masked-image"
                    else:
                        log(f"{source.name}: page {page_number + 1}, scan {width}x{height}")
                        extracted = document.extract_image(xref)
                        scan = temporary / f"scan-{xref}.{extracted['ext']}"
                        scan.write_bytes(extracted["image"])
                        try:
                            _, corrected, _, _, fit, _, _ = _restore(
                                scan, profile=loaded, progress=progress, **options
                            )
                        except ValueError as error:
                            # Only an absent template is a normal skipped image. Bad input,
                            # failed blend estimation and other errors must abort the job.
                            if not str(error).startswith("No confident watermark match"):
                                raise
                            result.update(status="no-match", reason=str(error))
                            log(
                                f"  page {page_number + 1}: no confident watermark match; kept image"
                            )
                        else:
                            buffer = BytesIO()
                            Image.fromarray(corrected).save(buffer, format="PNG")
                            page.replace_image(xref, stream=buffer.getvalue())
                            del corrected, buffer
                            fit["source"] = str(source.resolve())
                            result.update(status="cleaned", fit=fit)
                    handled[xref] = result
                    page_report["images"].append(result)
                reports.append(page_report)
            staged = [temporary / path.name for path in outputs]
            if as_pdf:
                # Retain page content, geometry, metadata and searchable text. Save a
                # new unencrypted document; original access settings are not copied.
                document.save(
                    staged[0], garbage=4, deflate=True, encryption=pymupdf.PDF_ENCRYPT_NONE
                )
            else:
                for page_number, path in enumerate(staged):
                    pixmap = document[page_number].get_pixmap(
                        matrix=pymupdf.Matrix(dpi / 72, dpi / 72),
                        colorspace=pymupdf.csRGB,
                        alpha=False,
                    )
                    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
                    save_image(image, path)
            publish(staged, outputs)
    cleaned_count = sum(r.get("status") == "cleaned" for r in handled.values())
    log(f"  corrected {cleaned_count} embedded scan(s); wrote {len(outputs)} file(s)")
    return CleanResult(
        tuple(outputs),
        {
            "source": str(source.resolve()),
            "pages": reports,
            "cleaned_images": cleaned_count,
            "page_count": len(reports),
            "backend": "MuPDF",
            "export_dpi": None if as_pdf else dpi,
        },
    )
