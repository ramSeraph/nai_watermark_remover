# NAI watermark remover

Removes the translucent **NATIONAL ARCHIVES OF INDIA** lettering from scanned maps.
It works locally on image files and on scans embedded in PDFs.

## Usage

With Git, uv, and Python 3.11 or later, clone the repository and enter its directory.

```sh
git clone https://github.com/ramSeraph/nai_watermark_remover.git
cd nai_watermark_remover
```

Clean a scan and save the result as a PNG.

```sh
uv run nai-watermark-remover clean map.jpg map.cleaned.png
```

For a PDF, omit the output name to write `atlas.cleaned.pdf` beside the original.
Page layout and searchable text are preserved.

```sh
uv run nai-watermark-remover clean atlas.pdf
```

The tool refuses to overwrite files. For more options, run `uv run nai-watermark-remover clean --help`.
