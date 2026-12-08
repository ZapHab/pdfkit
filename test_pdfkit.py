"""
Offline tests for pdfkit. Creates real PDFs with pypdf - no network.

Run:  python test_pdfkit.py
"""

from __future__ import annotations

import io
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pdfkit
from pdfkit import InputError, parse_pages

FAILED = 0


def ok(label: str, condition: bool, detail: str = "") -> None:
    global FAILED
    if condition:
        print(f"OK   {label}")
    else:
        FAILED += 1
        print(f"FAIL {label} {detail}")


def make_pdf(path: Path, pages: int) -> Path:
    """Create a PDF with N blank pages (pypdf only, no external tools)."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    with path.open("wb") as fh:
        writer.write(fh)
    return path


def page_count(path: Path) -> int:
    from pypdf import PdfReader

    return len(PdfReader(str(path)).pages)


def run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = pdfkit.main(argv)
    return code, out.getvalue(), err.getvalue()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_parse_pages() -> None:
    ok("single page", parse_pages("3", 10) == [2])
    ok("range inclusive", parse_pages("1-3", 10) == [0, 1, 2])
    ok("mixed list", parse_pages("1,3-4", 10) == [0, 2, 3])
    ok("open end range", parse_pages("8-", 10) == [7, 8, 9])
    ok("open start range", parse_pages("-3", 10) == [0, 1, 2])
    ok("all keyword", parse_pages("all", 4) == [0, 1, 2, 3])
    ok("dedupes", parse_pages("1,1,2", 10) == [0, 1])

    for spec, why in [("", "empty"), ("0", "zero"), ("11", "past end"),
                      ("5-2", "reversed"), ("abc", "letters"), ("20-30", "range past end")]:
        try:
            parse_pages(spec, 10)
        except InputError:
            ok(f"rejects {why}", True)
        else:
            ok(f"rejects {why}", False, f"(spec={spec!r} accepted)")


def test_merge_split(tmp: Path) -> None:
    a = make_pdf(tmp / "a.pdf", 2)
    b = make_pdf(tmp / "b.pdf", 3)

    merged = tmp / "merged.pdf"
    code, out, err = run(["merge", str(a), str(b), "-o", str(merged)])
    ok("merge exit 0", code == 0, err)
    ok("merge pages summed", page_count(merged) == 5, str(page_count(merged)))
    ok("merge reports count", "5 pages" in out, out)

    part = tmp / "part.pdf"
    code, out, err = run(["split", str(merged), "--pages", "2-4", "-o", str(part)])
    ok("split exit 0", code == 0, err)
    ok("split page count", page_count(part) == 3, str(page_count(part)))

    code, out, err = run(["split", str(merged), "--pages", "99", "-o", str(tmp / "x.pdf")])
    ok("split out-of-range exit 1", code == 1)
    ok("split error message", "out of range" in err, err)


def test_merge_errors(tmp: Path) -> None:
    code, out, err = run(["merge", str(tmp / "only-one.pdf"), "-o", str(tmp / "o.pdf")])
    ok("merge <2 inputs exit 1", code == 1)
    ok("merge error message", "at least two" in err, err)

    a = make_pdf(tmp / "a2.pdf", 1)
    code, out, err = run(["merge", str(a), str(tmp / "missing.pdf"), "-o", str(tmp / "o.pdf")])
    ok("missing input exit 1", code == 1)
    ok("missing message", "not found" in err, err)

    notpdf = tmp / "note.txt"
    notpdf.write_text("hello", encoding="utf-8")
    code, out, err = run(["merge", str(a), str(notpdf), "-o", str(tmp / "o.pdf")])
    ok("non-pdf input exit 1", code == 1)
    ok("non-pdf message", "not a PDF" in err, err)

    corrupt = tmp / "corrupt.pdf"
    corrupt.write_bytes(b"%PDF-1.4 this is not really a pdf")
    code, out, err = run(["info", str(corrupt)])
    ok("corrupt pdf exit 2", code == 2, f"code={code} err={err}")


def test_rotate(tmp: Path) -> None:
    src = make_pdf(tmp / "rot.pdf", 4)
    out_path = tmp / "rotated.pdf"
    code, out, err = run(["rotate", str(src), "--pages", "1,3", "--angle", "90",
                          "-o", str(out_path)])
    ok("rotate exit 0", code == 0, err)
    ok("rotate keeps pages", page_count(out_path) == 4)

    from pypdf import PdfReader
    reader = PdfReader(str(out_path))
    rot = [int(p.get("/Rotate", 0)) for p in reader.pages]
    ok("selected pages rotated", rot[0] == 90 and rot[2] == 90, str(rot))
    ok("other pages untouched", rot[1] == 0 and rot[3] == 0, str(rot))

    code, out, err = run(["rotate", str(src), "--angle", "45", "-o", str(tmp / "r2.pdf")])
    ok("bad angle exit 1", code == 1)
    ok("angle message", "multiple of 90" in err, err)


def test_text_and_info(tmp: Path) -> None:
    # blank pages have no text -> should exit 2 with a clear message
    blank = make_pdf(tmp / "blank.pdf", 2)
    code, out, err = run(["text", str(blank)])
    ok("blank pdf exit 2", code == 2)
    ok("blank message", "no extractable text" in err, err)

    code, out, err = run(["info", str(blank)])
    ok("info exit 0", code == 0, err)
    ok("info page count", "Pages:      2" in out, out)
    ok("info filename", "blank.pdf" in out, out)
    ok("info encrypted field", "Encrypted:" in out, out)

    code, out, err = run(["info", str(tmp / "nope.pdf")])
    ok("info missing file exit 1", code == 1)


def test_cli_validation(tmp: Path) -> None:
    pdf = make_pdf(tmp / "v.pdf", 1)
    code, out, err = run(["text", str(tmp / "missing.pdf")])
    ok("text missing file exit 1", code == 1)
    code, out, err = run(["split", str(pdf), "--pages", "", "-o", str(tmp / "s.pdf")])
    ok("empty pages exit 1", code == 1)


def main() -> int:
    test_parse_pages()
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        test_merge_split(tmp)
        test_merge_errors(tmp)
        test_rotate(tmp)
        test_text_and_info(tmp)
        test_cli_validation(tmp)

    print()
    if FAILED:
        print(f"{FAILED} TEST(S) FAILED")
        return 1
    print("ALL PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
