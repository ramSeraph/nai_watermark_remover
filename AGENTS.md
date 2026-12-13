# Repository Guidelines

## Project Structure & Module Organization

This Python 3.11+ package removes NAI watermarks using template fitting and inverse alpha compositing. Source lives in `src/nai_watermark_remover/`: `core.py` handles numerical processing, `api.py` exposes diagnostic image processing, `files.py` handles single-output workflows, `pdf.py` processes PDFs, and `cli.py` provides command-line entry points. `profiles.py` loads profiles; `data/` contains the runtime profile and template.

`tests/` covers numerical behavior, APIs, CLI, profiles, file formats, and host transport. `research/` holds historical calibration experiments. `output/` and `dist/` contain local results and build artifacts; keep them out of commits.

## Build, Test, and Development Commands

Run commands from the repository root:

- `uv sync --group dev`: install runtime and development dependencies.
- `uv run nai-watermark-remover clean input.jpg output.png`: process an image locally; PDF inputs are also supported.
- `uv run pytest`: run the test suite.
- `uv run ruff check src tests`: check lint rules and import ordering.
- `uv run ruff format --check src tests`: verify formatting; omit `--check` to apply it.
- `uv build`: build wheel and source distributions.
- `uv run twine check dist/*`: validate distribution metadata.

## Coding Style & Naming Conventions

Use four-space indentation, a 100-character line limit, and Python 3.11-compatible syntax. Follow Ruff configuration in `pyproject.toml`. Use `snake_case` for functions and modules, `PascalCase` for classes, and leading underscores for private helpers. Follow existing public API type annotations and keep numerical processing separate from file I/O.

## Testing Guidelines

Use pytest with `test_*.py` files and `test_*` functions. Reuse fixtures in `tests/conftest.py` and temporary directories for file outputs. No coverage percentage is configured. Test changed behavior, particularly overwrite refusal, registration, PDF preservation, and unchanged pixels outside the mask before encoding.

Optional scan regressions: `NAI_TEST_SCANS=/path/to/scans uv run pytest tests/test_real_scans.py`. Missing reference scans are skipped; ordinary tests use synthetic inputs.

## Commit & Pull Request Guidelines

No existing commit history is available to establish conventions. Use concise imperative subjects, such as `Fix PDF output naming`. Keep commits focused. PRs should explain behavior changes, link relevant issues, and report test/lint results. Include before/after crops for image-processing changes and update documentation for CLI/API changes.

## Configuration & Data

Keep scans, generated images, and private `.local/build-host.json` connection settings out of commits. Preserve the refusal to overwrite inputs or existing outputs. Keep runtime template assets in `src/nai_watermark_remover/data/`.
