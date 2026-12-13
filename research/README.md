# Calibration provenance

`calibration-prototype.tar.gz` retains the original font search, geometry fitting,
antialiasing refinement and per-letter fitting scripts, their fit JSON records,
and the intermediate mask used by the final letter-fitting pass. The final
runtime template and profile live only in `src/nai_watermark_remover/data/`.

These are historical experiments, not supported commands. They retain the original
machine-specific input/font paths and the old `watermark/scratch/` output paths.
They must be adapted before running again. The final prototype's JSON writer also
needs NumPy integer conversion; its partial `letters.json` was not retained.

Generated scratch previews, intermediate images, duplicate final results and the
obsolete standalone application were removed. This archive is not required by
the package and is excluded from both release distributions.
