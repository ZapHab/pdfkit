"""
pdfkit - practical PDF utilities from the command line.

merge, split, extract text, rotate, compress and inspect PDF files.
Built on pypdf with clear errors, exit codes and offline tests.

Usage:
    pdfkit.py merge a.pdf b.pdf -o out.pdf
    pdfkit.py split doc.pdf --pages 1-3,7 -o part.pdf
    pdfkit.py text doc.pdf
    pdfkit.py rotate doc.pdf --pages all --angle 90 -o rotated.pdf
    pdfkit.py info doc.pdf

Exit codes: 0 = success, 1 = usage/input error, 2 = processing failure.

Author: Edward Kikot
License: MIT
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

try:
    from pypdf import PdfReader, PdfWriter
    from pypdf.errors import PdfReadError
except ImportError:  # pragma: no cover - handled in main()
    PdfReader = PdfWriter = None  # type: ignore[assignment]

    class PdfReadError(Exception):  # type: ignore[no-redef]
        pass


class PdfkitError(Exception):
    """Base class for pdfkit errors."""


class InputError(PdfkitError):
    """Bad arguments or unreadable input (exit code 1)."""


class ProcessingError(PdfkitError):
    """PDF operation failed (exit code 2)."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def open_reader(path: Path) -> Any:
    if not path.exists():
        raise InputError(f"file not found: {path}")
    if path.suffix.lower() != ".pdf":
        raise InputError(f"not a PDF: {path}")
    try:
        return PdfReader(str(path))
    except PdfReadError as exc:
        raise ProcessingError(f"cannot read {path.name}: {exc}") from exc
    except OSError as exc:
        raise InputError(f"cannot open {path.name}: {exc}") from exc


def parse_pages(spec: str, total: int) -> list[int]:
    """Parse '1-3,7,10-' into zero-based page indexes.

    Ranges are 1-based and inclusive; 'open' ranges (5-, -3) are allowed.
    Raises InputError for empty/invalid/out-of-range selections.
    """
    spec = spec.strip().lower()
    if not spec:
        raise InputError("empty page selection")

    pages: list[int] = []
    for chunk in spec.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if chunk in ("all", "*"):
            return list(range(total))
        try:
            if "-" in chunk[1:] or chunk.startswith("-"):
                if chunk.startswith("-"):
                    start_s, end_s = "", chunk[1:]
                else:
                    start_s, _, end_s = chunk.partition("-")
                start = int(start_s) if start_s.strip() else 1
                end = int(end_s) if end_s.strip() else total
            else:
                start = end = int(chunk)
        except ValueError as exc:
            raise InputError(f"invalid page selection: {chunk!r}") from exc
        if start < 1 or end > total or start > end:
            raise InputError(
                f"pages '{chunk}' out of range (document has {total} pages)"
            )
        pages.extend(range(start - 1, end))

    if not pages:
        raise InputError(f"no pages selected from '{spec}'")
    # dedupe, keep order
    seen: set[int] = set()
    ordered = [p for p in pages if not (p in seen or seen.add(p))]
    return ordered


def require_pypdf() -> None:
    if PdfReader is None:
        raise InputError(
            "pypdf is not installed:  pip install pypdf"
        )


def save(writer: Any, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with out.open("wb") as fh:
            writer.write(fh)
    except OSError as exc:
        raise ProcessingError(f"cannot write {out}: {exc}") from exc


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def cmd_merge(args: argparse.Namespace) -> int:
    if len(args.inputs) < 2:
        raise InputError("merge needs at least two input files")

    writer = PdfWriter()
    total = 0
    for name in args.inputs:
        reader = open_reader(Path(name))
        for page in reader.pages:
            writer.add_page(page)
            total += 1

    out = Path(args.output or "merged.pdf")
    save(writer, out)
    print(f"merged {len(args.inputs)} file(s), {total} pages -> {out}")
    return 0


def cmd_split(args: argparse.Namespace) -> int:
    reader = open_reader(Path(args.input))
    pages = parse_pages(args.pages, len(reader.pages))

    writer = PdfWriter()
    for index in pages:
        writer.add_page(reader.pages[index])

    out = Path(args.output or "split.pdf")
    save(writer, out)
    print(f"extracted {len(pages)} page(s) -> {out}")
    return 0


def cmd_rotate(args: argparse.Namespace) -> int:
    if args.angle % 90 != 0:
        raise InputError("--angle must be a multiple of 90")

    reader = open_reader(Path(args.input))
    pages = parse_pages(args.pages, len(reader.pages))

    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        if index in pages:
            page.rotate(args.angle)
        writer.add_page(page)

    out = Path(args.output or "rotated.pdf")
    save(writer, out)
    print(f"rotated {len(pages)} page(s) by {args.angle}° -> {out}")
    return 0


def cmd_text(args: argparse.Namespace) -> int:
    reader = open_reader(Path(args.input))
    pages = parse_pages(args.pages, len(reader.pages)) if args.pages else list(range(len(reader.pages)))

    chunks: list[str] = []
    for index in pages:
        try:
            text = reader.pages[index].extract_text() or ""
        except Exception as exc:  # noqa: BLE001 - pypdf internals vary
            raise ProcessingError(
                f"cannot extract text from page {index + 1}: {exc}"
            ) from exc
        if args.page_numbers:
            chunks.append(f"--- page {index + 1} ---\n{text}")
        else:
            chunks.append(text)

    output = "\n".join(chunks).strip()
    if not output:
        print("no extractable text (scanned/image PDF?)", file=sys.stderr)
        return 2

    if args.out:
        Path(args.out).write_text(output + "\n", encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(output)
    return 0


def cmd_info(args: argparse.Namespace) -> int:
    reader = open_reader(Path(args.input))
    meta = reader.metadata or {}

    lines = [
        f"File:       {Path(args.input).name}",
        f"Pages:      {len(reader.pages)}",
        f"Encrypted:  {reader.is_encrypted}",
    ]
    for key, label in (("title", "Title"), ("author", "Author"),
                       ("subject", "Subject"), ("creator", "Creator")):
        value = getattr(meta, key, None)
        if value:
            lines.append(f"{label + ':':<11}{value}")

    # size estimate
    try:
        size = Path(args.input).stat().st_size
        if size > 1_048_576:
            lines.append(f"Size:       {size / 1_048_576:.1f} MB")
        else:
            lines.append(f"Size:       {size // 1024} KB")
    except OSError:
        pass

    print("\n".join(lines))
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pdfkit",
        description="Merge, split, extract, rotate and inspect PDF files.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_merge = sub.add_parser("merge", help="merge PDFs into one file")
    p_merge.add_argument("inputs", nargs="+", help="PDF files to merge")
    p_merge.add_argument("-o", "--output", help="output file (default: merged.pdf)")

    p_split = sub.add_parser("split", help="extract pages into a new PDF")
    p_split.add_argument("input", help="source PDF")
    p_split.add_argument("--pages", required=True,
                         help="pages like '1-3,7' or 'all' (1-based)")
    p_split.add_argument("-o", "--output", help="output file (default: split.pdf)")

    p_rotate = sub.add_parser("rotate", help="rotate pages")
    p_rotate.add_argument("input", help="source PDF")
    p_rotate.add_argument("--pages", default="all",
                          help="pages like '1-3,7' (default: all)")
    p_rotate.add_argument("--angle", type=int, default=90,
                          help="degrees, multiple of 90 (default: 90)")
    p_rotate.add_argument("-o", "--output", help="output file (default: rotated.pdf)")

    p_text = sub.add_parser("text", help="extract text")
    p_text.add_argument("input", help="source PDF")
    p_text.add_argument("--pages", help="restrict to pages, e.g. '1-3'")
    p_text.add_argument("--page-numbers", action="store_true",
                        help="prefix each page with its number")
    p_text.add_argument("--out", help="write text to a file instead of stdout")

    p_info = sub.add_parser("info", help="show metadata and page count")
    p_info.add_argument("input", help="source PDF")

    return parser


COMMANDS = {
    "merge": cmd_merge,
    "split": cmd_split,
    "rotate": cmd_rotate,
    "text": cmd_text,
    "info": cmd_info,
}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        require_pypdf()
        return COMMANDS[args.command](args)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except ProcessingError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
