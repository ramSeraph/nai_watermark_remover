# nai-watermark-remover

Remove the translucent **NATIONAL ARCHIVES OF INDIA** text watermark from scanned
maps using a fitted template and inverse alpha compositing.

The package includes the antialiased lettering template. It locates the watermark,
refines its alignment, estimates opacity, and corrects the original RGB pixels.
It does not require a font installation, an API key, a GPU, or a remote service.
Processing takes place on your machine.

This is an early, specialized tool. The bundled template was calibrated on the
Abhilekh 18E (1913) scan and successfully applied to 41E (1921). It is not a
general-purpose watermark remover. Inspect each result before using it.

## Install

Requires Python 3.11 or later. From a source checkout:

```sh
pip install .
```

Or install a locally built wheel:

```sh
pip install dist/nai_watermark_remover-0.1.0-py3-none-any.whl
```

Once a release has been uploaded to PyPI, installation will be:

```sh
pip install nai-watermark-remover
# Alternatively, install an isolated command with uv:
uv tool install nai-watermark-remover
```

NumPy, SciPy, Pillow, headless OpenCV and PyMuPDF (MuPDF) are installed as dependencies. Installation
may download these packages; processing images requires no network access.

## Command line

For a single image or PDF, use `clean`:

```sh
nai-watermark-remover clean input.jpg output.png
nai-watermark-remover clean input.jpg
nai-watermark-remover clean input.jpg --ext png
nai-watermark-remover clean input.pdf
nai-watermark-remover clean input.pdf --ext png --dpi 300
```

Without an output name, the result is written beside the input as
`input.cleaned.ext`, using the input extension. `--ext` (or `--extension`) changes
the suffix and actual encoding, including when an output name is explicit. A
multi-page PDF exported to images produces `input.cleaned.page-001.png`,
`input.cleaned.page-002.png`, and so on. An explicit `result.png` instead gives
`result.page-001.png`, etc. A one-page PDF produces just one image without numbering.

This mode writes only the requested file(s), with no mask or diagnostic sidecars.
It supports PNG, JPEG, TIFF, lossless WebP and PDF. PNG/TIFF/WebP preserve corrected
RGB pixels losslessly. JPEG uses quality 95 with no chroma subsampling, and re-encodes
the whole image; pixels outside the mask can therefore change in the saved JPEG.
Original files and existing outputs are never overwritten.

For image batches with diagnostic outputs, the original command remains available:

```sh
nai-watermark-remover scan.jpg --output-dir cleaned
nai-watermark-remover first.jpg second.jpg --output-dir batch
python -m nai_watermark_remover scan.jpg --output-dir cleaned
```

The default output directory is `./cleaned`, relative to your working directory.
Original files are preserved. Existing output files cause an error rather than
being overwritten. Inputs with the same filename stem need separate output
directories. A batch continues after individual failures and returns a nonzero
exit status if any input fails.

| Output | Contents |
| --- | --- |
| `.cleaned.png` | Full-resolution RGB result, saved losslessly |
| `.mask.png` | 16-bit fractional letter coverage, before multiplication by opacity |
| `.preview.jpg` | Reduced full-image preview |
| `.comparison.jpg` | Rotated close-up: original above corrected |
| `.fit.json` | Source/template hashes, transform, opacity, version and checks |

Additional fitting options (also accepted by `clean`):

```sh
nai-watermark-remover scan.jpg --angle 45 --force-register
nai-watermark-remover clean scan.jpg --min-correlation 0.20
nai-watermark-remover scan.jpg --opacity 0.10 --color 0
nai-watermark-remover scan.jpg --profile my-profile/profile.json
nai-watermark-remover --help
```

By default, matching tries **45°, 135°, −45°, and −135°**, then refines the
strongest match. A custom profile uses its own angle and its quarter-turn variants.
`--angle` restricts the search to one initial angle above horizontal; the local
refinement only makes small adjustments. Every best candidate proceeds through
refinement and blend fitting, regardless of its search score. The fitted opacity
must be credible before correction is applied. `--min-correlation` optionally adds
a search-score floor **after fitting**; it is disabled by default. Fit reports
include the selected angle, every candidate's score, and a `low_search_score`
review flag for scores below 0.15. That flag does not reject a result. Checking four
orientations takes longer than an explicit single-angle search.

Supplying both `--opacity` and `--color` bypasses blend estimation and its opacity
validation; reports identify this as `blend_validation: "manual"`.
`--color 0` means black and `--color 255` means white. The bundled profile was fitted
for a nearly black watermark with about 10% opacity. An exact SHA-256 match to the
calibration image reuses its fitted transform, unless `--force-register` is supplied
or the angle is changed.

## PDF processing

PDF support uses **PyMuPDF / MuPDF**. It extracts embedded raster scans at their
native pixel dimensions, corrects images that confidently match the template, and
replaces only those image objects. PDF-to-PDF retains page sizes, placement, rotation,
searchable text and metadata pages, without rasterizing entire pages. Corrected
scans are stored losslessly, so output PDFs can be considerably larger than JPEG-based
inputs. The supplied six-page NAI example has two raster scans and four text pages.

Images with no confident template match are retained and reported as skipped;
images smaller than 256 pixels on either side or with soft masks are also retained.
Other fitting errors stop processing. This path targets raster watermarks in NAI
scans, not separate PDF text/vector watermark objects. A document containing only
text pages is preserved. PDF output is unencrypted; files requiring an opening
password must first be supplied as an unlocked copy.

PDF-to-image exports render every page after correction, including text-only pages.
`--dpi` defaults to 300 and controls that rendering resolution; it does not change
embedded scan resolution for PDF-to-PDF. For image-to-PDF it controls the physical
page size, while keeping the original pixel dimensions. Batch mode accepts PDF
inputs too, producing one `.cleaned.pdf` per input in `--output-dir`.

## Python API

For a single output file, or images exported from a PDF:

```python
from nai_watermark_remover import clean_file

result = clean_file("input.jpg", extension="png")
print(result.outputs)  # Tuple of written paths; no diagnostic files.

result = clean_file("input.pdf", "result.png", dpi=300)
print(result.outputs)  # One path per page for a multi-page PDF.
print(result.report["cleaned_images"])
```

`clean_file` accepts the same fitting options as `remove_watermark`. For a raster
image, its report explicitly distinguishes the before-encoding pixel check from
the output encoding. For PDF inputs its report records each image's status and fit.

For diagnostic image outputs:

```python
from nai_watermark_remover import load_profile, remove_watermark

# Loading once avoids reading the bundled template again for each image.
profile = load_profile()
result = remove_watermark(
    "scan.jpg",
    output_dir="cleaned",
    profile=profile,
    progress=print,  # Optional; the API is silent by default.
)

print(result.cleaned)
print(result.report["opacity"])
assert result.report["outside_mask_unchanged"]
```

`RemovalResult` exposes `cleaned`, `mask`, `preview`, `comparison`, and `fit` paths,
plus a `report` dictionary. Expected file/input/fit failures raise `OSError` or
`ValueError`. An existing output raises `FileExistsError`. Encodings are staged
before outputs are created; existing files are checked again with exclusive opens.

## How it works

1. Search a reduced, rotated red-channel image at four quarter-turn orientations
   using normalized cross-correlation between filtered image and template edges.
   Candidate scales are based on image width, height and diagonal ratios to the
   reference. Compare all orientations and select the strongest candidate without
   rejecting low search scores.
2. Refine translation, horizontal/vertical scale and a small angle correction at
   multiple resolutions. Clip extreme filtered intensities to limit interference
   from dark map lines.
3. Fit neutral watermark color and opacity from brightness changes around letter
   boundaries using a robust loss. Reject implausible fitted opacity (outside
   0.02–0.35), then apply an optional user-specified search-score floor. PDF images
   rejected at this stage are retained unchanged.
4. Warp the fractional template onto the original image and invert the blend:

```text
a = opacity * coverage
observed = original * (1 - a) + watermark_color * a
restored = (observed - watermark_color * a) / (1 - a)
```

Compositing is modeled in stored RGB values. The saved map is not geometrically
resampled or inpainted. EXIF orientation is applied and the input is converted to
RGB first; pixels outside the mask are then checked for exact equality. Embedded
ICC profiles are retained. The scan's other EXIF metadata is not copied.

## Limits and custom profiles

The default search expects the same phrase, lettering, diagonal angle (including
quarter-turn rotations), and similar relative size. Correlation is a heuristic,
not a probability or a guarantee. Dense map lines can suppress a correctly aligned
watermark's score: verified candidates have scored as low as 0.125 while fitting
approximately 10% opacity. Search scores rank candidates; the later blend fit is
the default rejection check. Plausible opacity alone is not a proof of correct
identification, so inspect output comparisons, especially low-score results.
`--min-correlation 0.20` adds the earlier score criterion after fitting. JPEG compression and
imperfect edge alignment can leave faint traces. Opaque or repeated watermarks,
different text, or different fonts need a different template. The opacity estimator
assumes a neutral watermark color. Large scans can use substantial RAM.

A custom profile is a JSON file with an adjacent 16-bit grayscale PNG:

```json
{
  "schema_version": 1,
  "text": "NATIONAL ARCHIVES OF INDIA",
  "reference_size": [5628, 7034],
  "opacity": 0.10,
  "color": 0,
  "angle_degrees": 45,
  "template": "template.png"
}
```

Template values 0 and 65535 represent zero and full coverage. The template is a
horizontal text strip, including padding. Its pixel dimensions must correspond to
the scale used on an image of `reference_size`. Optional `reference_sha256` and
`reference_image_to_template` fields must be supplied together; the latter is a
2x3 affine matrix mapping reference-image pixel coordinates to template coordinates.
Generating a new calibrated font template is currently a manual process; this
release loads existing profiles rather than providing a calibration command.

The bundled template contains rendered, fitted glyph shapes, not map patches or a
font file. Original scans and generated map images are not distributed.

## Project layout

- `src/nai_watermark_remover/`: package code; `data/` holds the sole runtime
  copies of the fitted profile and template.
- `tests/`: synthetic, CLI, profile-validation and optional real-scan regression tests.
- `pyproject.toml`, `uv.lock`: package configuration and reproducible development dependencies.
- `README.md`, `LICENSE`, `CHANGELOG.md`: documentation, Unlicense and release history.
- `research/`: a small historical calibration archive; not required at runtime or
  included in distributions.
- `output/`: retained local scan results and explanatory images, excluded from distributions.
- `dist/`: built release files, reproducible with `uv build`.
- `.venv/`: the local Python environment, reproducible with `uv sync --group dev`.

Use the installed command or `python -m nai_watermark_remover`; the old standalone
launcher and verification script have been replaced by the package and test suite.

## Remote host workflow

`build-host` provides SSH commands, rsync transfers and loopback-only tunnels.
It was copied from the JOG project and adapted to sync this package, including
`pyproject.toml`, `uv.lock`, `LICENSE` and the bundled watermark template. It excludes
private configuration, virtual environments, input scans, outputs, builds and research.
Sync never requests deletion of remote files.

Connection settings live in the ignored, private `.local/build-host.json`:

```json
{
  "host": "user@host",
  "key": "~/.ssh/key",
  "root": "/remote/workspace/nai_watermark_remover",
  "code": "code",
  "venv": "code/.venv"
}
```

Transfers are relative to `root`; commands run in `root/code`. The environment path
matches the `.venv` that `uv sync` creates there. SSH and rsync must be available,
and the remote host needs Python and uv for the example below.

```sh
./build-host --dry-run sync
./build-host sync
./build-host run uv sync --group dev
./build-host run mkdir -p ../inputs ../output
./build-host push /path/to/scan.pdf --to inputs/
./build-host run uv run nai-watermark-remover clean ../inputs/scan.pdf ../output/scan.cleaned.pdf
./build-host pull output/scan.cleaned.pdf --to output/
```

`--config PATH` selects another connection config. `run` quotes its arguments;
use an explicit `bash -lc` command when shell syntax is needed. `shell` opens an
interactive session. `tunnel --local-port 8767 --remote-port 8767 --detach` forwards
a service bound to remote localhost. The private connection config is never part
of a package distribution or source sync.

## Development and release

```sh
uv sync --group dev
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv build
uv run twine check dist/*
```

To run optional regression tests against the two local scans:

```sh
NAI_TEST_SCANS=/path/to/scans uv run pytest tests/test_real_scans.py
```

That directory must contain `abhilekh_253k_18E_1913.jpg` and/or
`abhilekh_253k_41E_1921.jpg`. Missing scans are skipped; ordinary tests use synthetic
images and the bundled template. The optional tests also check registration after
resizing and shifting the reference scan.

Version is defined in `src/nai_watermark_remover/__init__.py`. Build and inspect
both distributions, install the wheel into a clean environment, then publish the
reviewed artifacts with `uv publish dist/*` when ready. No upload is part of the
build or test commands.

This project's code is released under the Unlicense. See [LICENSE](LICENSE).
Dependencies retain their own licenses, including
[PyMuPDF/MuPDF's AGPL or commercial licensing](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright).
