"""Measure the local PDF corpus without saving document text or performing OCR."""
import argparse
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import pymupdf

if __package__:
    from . import documents as docs
else:
    import documents as docs


@dataclass(frozen=True)
class Thresholds:
    rich_chars: int = 200
    scan_chars: int = 50
    image_fraction: float = 0.6

    def __post_init__(self) -> None:
        if not 0 <= self.scan_chars < self.rich_chars or not 0 < self.image_fraction <= 1:
            raise ValueError("Require 0 <= scan_chars < rich_chars and 0 < image_fraction <= 1")


def inspect_page(page: pymupdf.Page, limits: Thresholds) -> dict:
    count = len(page.get_text("text").strip())
    # Image boxes are unrotated. Largest clipped box avoids double counting overlapping images.
    bounds = page.rect * page.derotation_matrix
    images = page.get_image_info()
    area = max(((pymupdf.Rect(im["bbox"]) & bounds).get_area() for im in images), default=0)
    coverage = area / bounds.get_area()
    scanned = count <= limits.scan_chars and coverage >= limits.image_fraction
    blank = not count and not images and not page.get_drawings() and not page.first_annot
    return dict(characters=count, text_class="rich" if count >= limits.rich_chars else "sparse",
                image_count=len(images), largest_image_fraction=round(coverage, 4),
                likely_scanned=scanned, blank_candidate=bool(blank))


def audit_document(doc: docs.Document, path: Path, limits: Thresholds, note: dict) -> tuple[dict, list]:
    row = dict(document_id=doc.document_id, filename=doc.filename, document_type=doc.document_type,
               metadata_status=doc.metadata_verification_status, sha256=None, size_bytes=None,
               valid_pdf=False, encrypted=None, password_required=None, page_count=0,
               text_characters=0, text_rich_pages=0, sparse_text_pages=0, likely_scanned_pages=0,
               blank_page_candidates=0, extraction_errors=[], ocr_requirement="unknown",
               recommended_ingestion_status="manual_review", inspection=None)
    pages = []
    try:
        if path.is_symlink() or not path.is_file():
            row["extraction_errors"].append("Missing or unsafe local file")
            return row, pages
        row.update(size_bytes=path.stat().st_size, sha256=docs.sha256(path))
        if not docs.valid_pdf(path):
            row["extraction_errors"].append("Invalid PDF")
            return row, pages
        row["valid_pdf"] = True
        if note and note["sha256"] != row["sha256"]:
            note = {"review": "Source bytes changed. Repeat the visual inspection."}
        row["inspection"] = note.get("review")
        with pymupdf.open(path) as pdf:
            row.update(page_count=pdf.page_count, password_required=bool(pdf.needs_pass),
                       encrypted=bool(pdf.needs_pass or (pdf.metadata or {}).get("encryption")))
            for number in range(1, pdf.page_count + 1):
                item = dict(document_id=doc.document_id, filename=doc.filename,
                            page_number=number, error=None)
                try:
                    if pdf.needs_pass:
                        raise PermissionError("Password required")
                    item.update(inspect_page(pdf[number - 1], limits))
                except Exception as exc:
                    # A damaged page must not discard diagnostics from the rest of the file.
                    item["error"] = type(exc).__name__
                    row["extraction_errors"].append(f"Page {number} - {item['error']}")
                else:
                    row["text_characters"] += item["characters"]
                    row["text_rich_pages"] += item["text_class"] == "rich"
                    row["sparse_text_pages"] += item["text_class"] == "sparse"
                    row["likely_scanned_pages"] += item["likely_scanned"]
                    row["blank_page_candidates"] += item["blank_candidate"]
                    item["ocr_candidate"] = (item["likely_scanned"]
                                             and number not in note.get("photograph_pages", []))
                    item["check_visible_text"] = number in note.get("check_text_pages", [])
                pages.append(item)
    except Exception as exc:
        row["extraction_errors"].append(type(exc).__name__)

    row["ocr_candidate_pages"] = [p["page_number"] for p in pages if p.get("ocr_candidate")]
    if row["extraction_errors"] or row["password_required"]:
        return row, pages
    if row["ocr_candidate_pages"]:
        row.update(ocr_requirement="likely", recommended_ingestion_status="ocr_required")
    else:
        row["ocr_requirement"] = "check_sparse_pages" if note.get("check_text_pages") else "not_indicated"
        review = (row["inspection"] or row["metadata_status"] == "manual_review"
                  or not row["text_rich_pages"] or any(
                      p["text_class"] == "sparse" and p["image_count"] and p["characters"] <= limits.scan_chars
                      for p in pages))
        if not review:
            row["recommended_ingestion_status"] = "text_ready"
    return row, pages


def markdown(report: dict) -> str:
    t = report["totals"]
    limits = report["thresholds"]
    lines = [
        "# Ask-IIITDM dataset audit", "",
        f"Measured {report['audited_at'][:10]} UTC using PyMuPDF {pymupdf.VersionBind}. "
        "See the [source registry](../data/manifest.json) and [visual inspection notes](../data/inspection_notes.json).",
        "",
        f"Of {t['candidates']} candidates, **{t['valid_pdfs']} valid PDFs** have "
        f"**{t['unique_pdfs']} distinct SHA-256 hashes** and {t['unique_pages']} pages after exact deduplication.",
        "",
        f"Across all local files, {t['page_count']} pages yielded {t['text_characters']:,} characters. "
        f"{t['text_rich_pages']} pages were text-rich and {t['sparse_text_pages']} sparse. "
        f"The sparse group includes {t['likely_scanned_pages']} likely scans and "
        f"{t['blank_page_candidates']} possible blanks. {t['ocr_candidates']} pages remain OCR candidates after review.",
        "",
        f"Encrypted files: {t['encrypted']}. Extraction errors: {t['errors']}. "
        "Opening a file and counting characters do not establish reading order or accuracy.",
        "",
        "## Categories", "", "| Category | Candidates | Valid | Pages |", "|---|---:|---:|---:|",
    ]
    for category, counts in sorted(report["categories"].items()):
        lines.append(f"| {category} | {counts['candidates']} | {counts['valid']} | {counts['pages']} |")
    lines += ["", "## Document results", "",
              "| Document ID | Pages | Characters | Rich | Sparse | Scan | Blank | Recommended action |",
              "|---|---:|---:|---:|---:|---:|---:|---|"]
    for r in report["documents"]:
        lines.append(f"| {r['document_id']} | {r['page_count']} | {r['text_characters']:,} | "
                     f"{r['text_rich_pages']} | {r['sparse_text_pages']} | {r['likely_scanned_pages']} | "
                     f"{r['blank_page_candidates']} | {r['recommended_ingestion_status']} |")
    lines += ["", "## Duplicate and download findings", ""]
    if not report["duplicate_groups"]:
        lines.append("No identical local PDF hashes. Different versions can still share text or pages.")
    for ids in report["duplicate_groups"].values():
        lines.append("- Identical bytes in " + ", ".join(ids))
    lines += ["", f"Latest run failures: {len(report['failed_downloads'])}. "
              f"Earlier failed attempts recorded in local run history: {len(report['prior_failures'])}."]
    for failure in report["prior_failures"] + report["failed_downloads"]:
        lines.append(f"- {failure['document_id']} — {failure['error']} ({failure['status']}).")
    lines += ["", "See the [build log](build-log.md) for URL corrections and source evidence.",
              "", "## Heuristics and review", "",
              f"Rich pages have at least {limits['rich_chars']} characters after trimming outer whitespace. "
              f"Shorter pages are sparse. A likely scan has at most {limits['scan_chars']} characters "
              f"and one image covering at least {limits['image_fraction']:.0%} of the page. "
              "Blank candidates have no extracted text, images, drawings or annotations. "
              "These tests can flag photos and miss fragmented images. PDF page numbers start at one.",
              "", "### Visual findings and metadata caveats", ""]
    for row in report["documents"]:
        if row["inspection"]:
            lines.append(f"- **{row['document_id']}** — {row['inspection']}")
        if row["metadata_status"] in ("partial", "manual_review"):
            lines.append(f"- **{row['document_id']}** — {row['verification_notes']}")
    lines += ["", "## Next steps", "",
              "1. Prioritize the following PDF pages for OCR review. No OCR was run.", ""]
    for row in report["documents"]:
        if row.get("ocr_candidate_pages"):
            numbers = ", ".join(map(str, row["ocr_candidate_pages"]))
            lines.append(f"   - {row['document_id']} — {numbers}")
    lines += ["", "2. Check sparse course pages, mixed scripts and calendar layouts against their renderings.",
              "3. Resolve term and version conflicts before treating any historical policy as current. "
              "Text-ready describes extraction potential only. Verify permissions before redistribution.", ""]
    return "\n".join(lines)


def audit(limits: Thresholds) -> None:
    manifest = docs.load_manifest()
    reports = docs.REPORTS
    reports.mkdir(parents=True, exist_ok=True)
    notes = json.loads((docs.ROOT / "data/inspection_notes.json").read_text(encoding="utf-8"))
    rows, pages = [], []
    categories = {}
    for doc in manifest:
        row, diagnostics = audit_document(doc, docs.RAW / doc.filename, limits, notes.get(doc.document_id, {}))
        row["verification_notes"] = doc.verification_notes
        rows.append(row)
        pages.extend(diagnostics)
        group = categories.setdefault(doc.document_type, Counter(candidates=0, valid=0, pages=0))
        group.update(candidates=1, valid=int(row["valid_pdf"]), pages=row["page_count"])
    valid = [r for r in rows if r["valid_pdf"]]
    unique = {r["sha256"]: r for r in valid}
    groups = docs.mark_duplicates(valid)
    totals = {key: sum(r[key] for r in rows) for key in (
        "page_count", "text_characters", "text_rich_pages", "sparse_text_pages",
        "likely_scanned_pages", "blank_page_candidates")}
    totals.update(candidates=len(rows), valid_pdfs=len(valid), unique_pdfs=len(unique),
                  unique_pages=sum(r["page_count"] for r in unique.values()),
                  encrypted=sum(bool(r["encrypted"]) for r in rows),
                  errors=sum(len(r["extraction_errors"]) for r in rows),
                  ocr_candidates=sum(bool(p.get("ocr_candidate")) for p in pages),
                  recommendations=dict(Counter(r["recommended_ingestion_status"] for r in rows)))
    latest = reports / "download_report.json"
    history = reports / "download_history.jsonl"
    current = json.loads(latest.read_text(encoding="utf-8")) if latest.exists() else {}
    prior = []
    if history.exists():
        for line in history.read_text(encoding="utf-8").splitlines():
            run = json.loads(line)
            if run.get("started_at") != current.get("started_at"):
                prior.extend(r for r in run["documents"] if r["status"].startswith("failed"))
    report = dict(audited_at=docs.utc_now(), thresholds=asdict(limits), totals=totals,
                  categories=categories, duplicate_groups=groups, documents=rows,
                  failed_downloads=[r for r in current.get("documents", []) if r["status"].startswith("failed")],
                  prior_failures=prior)
    docs.write_json(reports / "dataset_audit.json", report)
    with (reports / "page_audit.jsonl").open("w", encoding="utf-8") as output:
        for page in pages:
            output.write(json.dumps(page) + "\n")
    (docs.ROOT / "docs/dataset-audit.md").write_text(markdown(report), encoding="utf-8")
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rich-chars", type=int, default=200)
    parser.add_argument("--scan-chars", type=int, default=50)
    parser.add_argument("--image-fraction", type=float, default=0.6)
    audit(Thresholds(**vars(parser.parse_args())))
