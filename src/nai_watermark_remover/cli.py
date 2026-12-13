"""Command-line entry point."""

import argparse
import sys
from pathlib import Path

import cv2

from . import __version__
from .api import remove_watermark
from .core import DEFAULT_MIN_CORRELATION
from .files import clean_file
from .profiles import load_profile


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "clean":
        return clean_main(argv[1:])
    parser = argparse.ArgumentParser(
        description="Batch watermark removal with diagnostic outputs. For single files: nai-watermark-remover clean INPUT [OUTPUT]."
    )
    parser.add_argument(
        "images", type=Path, nargs="+", help="Input scans; originals are never overwritten."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path("cleaned"),
        help="Output directory (default: ./cleaned).",
    )
    parser.add_argument(
        "--profile", type=Path, help="Custom JSON profile; defaults to the bundled NAI template."
    )
    parser.add_argument(
        "--angle",
        type=float,
        help="Search only this angle above horizontal; default: try 45, 135, -45 and -135 degrees.",
    )
    parser.add_argument(
        "--opacity", type=float, help="Override opacity (strictly between 0 and 0.5)."
    )
    parser.add_argument(
        "--min-correlation",
        type=float,
        default=DEFAULT_MIN_CORRELATION,
        help="Optional search-score minimum, checked after fitting (default: disabled; range: 0 < score <= 1).",
    )
    parser.add_argument(
        "--color", type=float, help="Override neutral watermark value (0=black, 255=white)."
    )
    parser.add_argument(
        "--force-register", action="store_true", help="Refit even the calibration image."
    )
    args = parser.parse_args(argv)
    cv2.setNumThreads(4)
    try:
        profile = load_profile(args.profile)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    failed = False
    for source in args.images:
        try:
            if source.suffix.lower() == ".pdf":
                clean_file(
                    source,
                    args.output_dir / (source.stem + ".cleaned.pdf"),
                    profile=profile,
                    angle=args.angle,
                    min_correlation=args.min_correlation,
                    opacity=args.opacity,
                    color=args.color,
                    force_register=args.force_register,
                    progress=lambda message: print(message, flush=True),
                )
                continue
            remove_watermark(
                source,
                args.output_dir,
                profile=profile,
                angle=args.angle,
                min_correlation=args.min_correlation,
                opacity=args.opacity,
                color=args.color,
                force_register=args.force_register,
                progress=lambda message: print(message, flush=True),
            )
        except (OSError, ValueError, cv2.error) as error:
            failed = True
            print(f"{source}: {error}", file=sys.stderr, flush=True)
    return 1 if failed else 0


def clean_main(argv):
    parser = argparse.ArgumentParser(
        prog="nai-watermark-remover clean",
        description="Write only a cleaned image/PDF. Default: INPUT.cleaned.EXT beside the input.",
    )
    parser.add_argument("input", type=Path)
    parser.add_argument(
        "output", type=Path, nargs="?", help="Output filename, or prefix for PDF page exports."
    )
    parser.add_argument(
        "--ext",
        "--extension",
        dest="extension",
        help="Override output extension: png, jpg, jpeg, tif, tiff, webp or pdf.",
    )
    parser.add_argument(
        "--dpi",
        type=float,
        default=300,
        help="PDF-to-image render resolution, or image-to-PDF page DPI (default: 300).",
    )
    parser.add_argument("--profile", type=Path, help="Custom watermark profile.")
    parser.add_argument(
        "--angle",
        type=float,
        help="Search only this angle above horizontal; default: try 45, 135, -45 and -135 degrees.",
    )
    parser.add_argument("--opacity", type=float, help="Override opacity (0 < opacity < 0.5).")
    parser.add_argument(
        "--min-correlation",
        type=float,
        default=DEFAULT_MIN_CORRELATION,
        help="Optional search-score minimum, checked after fitting (default: disabled; range: 0 < score <= 1).",
    )
    parser.add_argument("--color", type=float, help="Override neutral watermark color (0..255).")
    parser.add_argument("--force-register", action="store_true", help="Refit the reference image.")
    args = parser.parse_args(argv)
    cv2.setNumThreads(4)
    try:
        clean_file(
            args.input,
            args.output,
            extension=args.extension,
            dpi=args.dpi,
            profile=args.profile,
            angle=args.angle,
            min_correlation=args.min_correlation,
            opacity=args.opacity,
            color=args.color,
            force_register=args.force_register,
            progress=lambda message: print(message, flush=True),
        )
    except (OSError, ValueError, cv2.error) as error:
        print(f"{args.input}: {error}", file=sys.stderr, flush=True)
        return 1
    return 0
