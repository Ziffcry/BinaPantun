"""Read source workbooks/PDFs without changing them; preserve provenance."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re


def clean(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def key(lines):
    return " ".join(re.findall(r"\w+", " ".join(lines).casefold()))


def split_poem(text):
    # Only accept unambiguous four-line records. Never truncate longer verses.
    lines = [clean(x) for x in str(text).splitlines() if clean(x)]
    if len(lines) == 1:
        lines = [clean(x) for x in re.split(r"(?<=[,;.!?])\s+", lines[0]) if clean(x)]
    return lines if len(lines) == 4 else None


def workbook_records(path, report):
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        # Prefer explicit line columns over a flattened duplicate sheet.
        dedicated = [s for s in book if s.title.strip().casefold() == "pantun 4 kerat"]
        if not dedicated and any(re.fullmatch(r"pantun \d+ kerat", s.title.strip().casefold()) for s in book):
            report["note"] = "Workbook has explicit verse-form sheets, but no four-line sheet; excluded."
            return
        sheets = dedicated or [s for s in book if s.title.strip().casefold() != "maklumat buku"]
        for sheet in sheets:
            rows = iter(sheet.iter_rows(values_only=True))
            headers = [clean(x).casefold() for x in next(rows, ())]
            columns = {v: i for i, v in enumerate(headers) if v}
            line_cols = [columns.get(f"baris {i}") for i in range(1, 5)]
            explicit = all(i is not None for i in line_cols) and "baris 5" not in columns
            if not explicit and "pantun" not in columns:
                continue
            def cell(row, name):
                i = columns.get(name)
                return clean(row[i]) if i is not None and i < len(row) else ""
            for row_num, row in enumerate(rows, 2):
                if not any(x is not None for x in row):
                    continue
                report["rows_seen"] += 1
                if explicit:
                    lines = [clean(row[i]) if i < len(row) else "" for i in line_cols]
                    if not all(lines):
                        lines = None
                elif cell(row, "kerat") and cell(row, "kerat") not in ("4", "4.0", "4 kerat"):
                    lines = None
                else:
                    lines = split_poem(cell(row, "pantun"))
                # Avoid malformed prose/metadata accidentally becoming an example.
                if not lines or any(not (2 <= len(re.findall(r"\w+", x)) <= 18) for x in lines):
                    report["excluded_rows"] += 1
                    continue
                yield {
                    "lines": lines, "theme": cell(row, "tema"),
                    "sources": [{"file": path.name, "sheet": sheet.title, "row": row_num,
                                 "book": cell(row, "sumber") or path.stem}],
                }
    finally:
        book.close()


def pdf_records(path, report):
    from pypdf import PdfReader
    reader = PdfReader(path)
    report["pages"] = len(reader.pages)
    report["ocr_required_pages"] = []
    report["review_required_pages"] = []
    # PDF layout/OCR is not trustworthy enough to silently add literary records.
    # Save extracted text for review, then import reviewed records as JSONL.
    pages = []
    for i, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        if len(re.findall(r"[A-Za-z]", text)) < 30:
            report["ocr_required_pages"].append(i)
        else:
            pages.append({"page": i, "text": text})
            report["review_required_pages"].append(i)
    report["status"] = "needs_ocr_or_review" if report["ocr_required_pages"] else "needs_review"
    return pages


def build(source, output):
    output.mkdir(parents=True, exist_ok=True)
    records = {}
    reports = []
    for path in sorted(source.iterdir()):
        if path.suffix.lower() not in (".xlsx", ".pdf", ".jsonl") or path.name.startswith("~$"):
            continue
        report = {"file": path.name, "rows_seen": 0, "excluded_rows": 0, "accepted_rows": 0}
        reports.append(report)
        try:
            if path.suffix.lower() == ".pdf":
                pages = pdf_records(path, report)
                (output / (path.stem + ".extracted.json")).write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
                continue
            if path.suffix.lower() == ".xlsx":
                candidates = workbook_records(path, report)
            else:
                candidates = []
                for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
                    if not line.strip():
                        continue
                    item = json.loads(line)
                    lines = item.get("lines", [])
                    if not isinstance(lines, list) or len(lines) != 4 or not all(isinstance(x, str) and clean(x) for x in lines):
                        report["excluded_rows"] += 1
                        continue
                    candidates.append({"lines": [clean(x) for x in lines], "theme": clean(item.get("theme")),
                                       "sources": [{"file": path.name, "row": n, "book": clean(item.get("source")) or path.stem}]})
            for item in candidates:
                report["accepted_rows"] += 1
                identity = key(item["lines"])
                if identity in records:
                    records[identity]["sources"].extend(item["sources"])
                    if item["theme"] and item["theme"] not in records[identity]["themes"]:
                        records[identity]["themes"].append(item["theme"])
                else:
                    item["id"] = hashlib.sha256(identity.encode()).hexdigest()[:16]
                    item["themes"] = [item["theme"]] if item["theme"] else []
                    records[identity] = item
            report["status"] = "imported" if report["accepted_rows"] else "no_four_line_records"
        except Exception as exc:
            report["status"] = "error"
            report["error"] = str(exc)
    data = list(records.values())
    (output / "pantun.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    summary = {"source_directory": str(source.resolve()), "unique_pantun": len(data),
               "duplicates_merged": sum(r["accepted_rows"] for r in reports) - len(data),
               "themes": dict(Counter(t for x in data for t in x["themes"])), "files": reports}
    (output / "import-report.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path(__file__).parent / "DATA PANTUN CSC575")
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "data")
    args = parser.parse_args()
    if not args.source.is_dir():
        parser.error("Supply your own source directory with --source PATH. The bundled examples work without importing.")
    result = build(args.source, args.output)
    print(json.dumps({"unique_pantun": result["unique_pantun"], "files": [{k: v for k, v in r.items() if k not in ("ocr_required_pages", "review_required_pages")} for r in result["files"]]}, indent=2))
    if not result["unique_pantun"] or any(x["status"] == "error" for x in result["files"]):
        raise SystemExit(1)
