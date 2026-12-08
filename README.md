# pdfkit

Practical PDF utilities from the command line: merge, split, extract text, rotate, inspect.

Built for the small PDF jobs that come up constantly — combine scans, pull out a page range, rotate scanned pages, dump text, check metadata. Clear errors, sensible exit codes, fully tested.

## Features

- **merge** — combine any number of PDFs into one
- **split** — extract page ranges (`1-3,7`, `8-`, `all`)
- **rotate** — rotate selected pages or the whole document
- **text** — extract text, optionally per page
- **info** — page count, metadata, encryption status, file size
- **Strict validation** — out-of-range pages, corrupt files and wrong types produce clear messages and proper exit codes
- **Offline tests** — 43 tests, PDFs generated in-process, no network

## Setup

```bash
git clone https://github.com/ZapHab/pdfkit.git
cd pdfkit
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # macOS/Linux
pip install -r requirements.txt
```

Requires Python 3.10+ and [pypdf](https://pypi.org/project/pypdf/).

## Usage

```bash
# Merge several PDFs
python pdfkit.py merge scan1.pdf scan2.pdf scan3.pdf -o combined.pdf

# Extract pages 1-3 and page 7
python pdfkit.py split report.pdf --pages 1-3,7 -o excerpt.pdf

# Extract everything after page 8
python pdfkit.py split report.pdf --pages 8- -o tail.pdf

# Rotate all pages 90° (e.g. sideways scans)
python pdfkit.py rotate scan.pdf --angle 90 -o upright.pdf

# Rotate only pages 2 and 4
python pdfkit.py rotate scan.pdf --pages 2,4 --angle 270 -o fixed.pdf

# Extract text (whole file or a range)
python pdfkit.py text report.pdf
python pdfkit.py text report.pdf --pages 1-5 --page-numbers --out part1.txt

# Inspect a file
python pdfkit.py info report.pdf
```

Example `info` output:

```
File:       report.pdf
Pages:      12
Encrypted:  False
Title:      Q4 Report
Size:       412 KB
```

## Page selection syntax

| Spec | Meaning |
|------|---------|
| `5` | page 5 |
| `2-5` | pages 2 through 5 (inclusive) |
| `8-` | page 8 to the end |
| `-3` | first 3 pages |
| `1,4,9` | specific pages |
| `all` | every page |

Pages are 1-based, matching what you see in a PDF viewer.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | Usage/input error (missing file, bad page range, wrong type) |
| 2 | Processing failure (corrupt PDF, no extractable text) |

## Tests

```bash
python test_pdfkit.py
```

Tests build real PDFs with pypdf in a temp directory — no fixtures, no network.

## Project structure

```
pdfkit/
├── pdfkit.py          # CLI + commands
├── test_pdfkit.py     # offline unit tests
├── requirements.txt
└── README.md
```

## License

MIT
