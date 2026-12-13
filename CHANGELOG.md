# Changelog

## 0.1.0

- Search four quarter-turn watermark orientations and choose the strongest match;
  preserve explicit `--angle` overrides and record all candidate scores.
- Refine and fit the strongest candidate before judging it. Replace the default
  search-score cutoff with later blend validation; retain `--min-correlation` as
  an optional check after fitting and flag low scores for review.
- Add `clean INPUT [OUTPUT]`, default adjacent filenames, and `--ext` overrides.
- Add MuPDF-backed PDF scan correction and numbered page-image exports with `--dpi`.
- Consolidate the source tree and preserve calibration provenance in a local research archive.

- Package the fitted NAI watermark template and reference profile.
- Provide a batch CLI and a Python API returning output paths and fit metadata.
- Retain registration, antialiasing and inverse compositing from the map prototype.
- Validate custom profiles, refuse output overwrites, and preserve scan ICC profiles.
- Include numerical, registration, CLI and file-processing tests.
