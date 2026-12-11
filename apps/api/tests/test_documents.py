"""Offline Phase 0C tests with synthetic PDFs and a mocked HTTP session."""
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pymupdf
import pytest
import requests
from pydantic import ValidationError

from scripts import documents as docs
from scripts import download_documents as downloader
from scripts.audit_documents import Thresholds, audit_document, inspect_page


@pytest.fixture
def candidate() -> docs.Document:
    return docs.load_manifest()[0]


@pytest.fixture
def pdf_bytes() -> bytes:
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40, 40), "An offline PDF fixture")
        return pdf.tobytes()


def response(status: int, content: bytes = b"", **headers: str) -> MagicMock:
    result = MagicMock(status_code=status, headers=headers)
    result.__enter__.return_value = result
    result.iter_content.return_value = [content]
    return result


def test_registry() -> None:
    registry = docs.load_manifest()
    assert len(registry) == 24
    assert {d.document_type for d in registry} >= {"curriculum", "circular", "calendar", "ordinance"}
    assert all(d.applicable_batches is None for d in registry if d.document_type == "curriculum")


@pytest.mark.parametrize("key", ["document_id", "filename"])
def test_duplicate_fields(candidate, key) -> None:
    other = dict(candidate.model_dump(), filename="other.pdf", document_id="other")
    other[key] = getattr(candidate, key).upper() if key == "filename" else candidate.document_id
    if key == "filename":
        other[key] = other[key].replace(".PDF", ".pdf")
    with pytest.raises(ValidationError, match="Duplicate"):
        docs.Manifest.model_validate([candidate, other])


@pytest.mark.parametrize("name", ["../x.pdf", r"C:\x.pdf", "x/y.pdf", "NUL.pdf", "aux.pdf",
                                  "COM1.pdf", "x.pdf:stream", "x.html", ".pdf", "a..pdf"])
def test_unsafe_filename(candidate, name) -> None:
    with pytest.raises(ValidationError):
        docs.Document.model_validate(dict(candidate.model_dump(), filename=name))


@pytest.mark.parametrize("source", ["http://iiitdm.ac.in/x", "https://iiitdm.ac.in.invalid/x",
                                    "https://notiiitdm.ac.in/x", "https://other.org@iiitdm.ac.in/x",
                                    "https://iiitdm.ac.in@other.org/x", "https://iiitdm.ac.in:8000/x",
                                    "https://example.org\\@iiitdm.ac.in/x"])
def test_untrusted_source(candidate, source) -> None:
    with pytest.raises(ValidationError):
        docs.Document.model_validate(dict(candidate.model_dump(), source_url=source))


@pytest.mark.parametrize("location", ["//outside.example/file.pdf", "http://iiitdm.ac.in/x",
                                      "https://iiitdm.ac.in.evil.example/file.pdf"])
def test_redirect_is_checked_before_request(tmp_path, candidate, location) -> None:
    session = Mock()
    session.get.return_value = response(302, Location=location)
    row = downloader.download(session, candidate, tmp_path)
    assert row["status"] == "failed" and "redirect" in row["error"]
    session.get.assert_called_once()
    assert not list(tmp_path.iterdir())


def test_redirect_success_and_skip(tmp_path, candidate, pdf_bytes) -> None:
    session = Mock()
    session.get.side_effect = [response(301, Location="/new.pdf"), response(200, pdf_bytes)]
    first = downloader.download(session, candidate, tmp_path)
    assert first["status"] == "downloaded"
    assert first["final_url"] == "https://old.iiitdm.ac.in/new.pdf"
    assert first["size_bytes"] == len(pdf_bytes)
    for call in session.get.call_args_list:
        assert call.kwargs["verify"] and not call.kwargs["allow_redirects"]
        assert call.kwargs["timeout"] == downloader.TIMEOUT
    again = downloader.download(session, candidate, tmp_path, previous=first)
    assert again["status"] == "skipped" and again["attempts"] == 0
    assert again["downloaded_at"] == first["downloaded_at"]
    assert session.get.call_count == 2


def test_valid_pdf_and_duplicate_detection(tmp_path, pdf_bytes) -> None:
    rows = []
    for name in ("a", "b"):
        path = tmp_path / f"{name}.pdf"
        path.write_bytes(pdf_bytes)
        assert docs.valid_pdf(path)
        rows.append(dict(document_id=name, sha256=docs.sha256(path)))
    assert docs.mark_duplicates(rows) == {rows[0]["sha256"]: ["a", "b"]}
    assert rows[0]["duplicate_group"] == rows[1]["duplicate_group"]


@pytest.mark.parametrize("payload", [b"", b"<html>Not a PDF</html>", b"%PDF-fake"])
def test_invalid_pdf_preserves_good_copy(tmp_path, candidate, pdf_bytes, payload) -> None:
    path = tmp_path / candidate.filename
    path.write_bytes(pdf_bytes)
    session = Mock()
    session.get.return_value = response(200, payload)
    result = downloader.download(session, candidate, tmp_path, refresh=True)
    assert result["status"] == "failed_preserved"
    assert result["sha256"] == docs.sha256(path)
    assert path.read_bytes() == pdf_bytes
    assert not list(tmp_path.glob("*.part"))


def test_refresh_detects_change(tmp_path, candidate, pdf_bytes) -> None:
    target = tmp_path / candidate.filename
    target.write_bytes(pdf_bytes)
    old_hash = docs.sha256(target)
    with pymupdf.open() as pdf:
        pdf.new_page()
        updated = pdf.tobytes()
    session = Mock()
    session.get.return_value = response(200, updated)
    assert downloader.download(session, candidate, tmp_path, refresh=True)["status"] == "refreshed"
    assert target.read_bytes() == updated
    assert (tmp_path / ".versions" / f"{old_hash}.pdf").read_bytes() == pdf_bytes
    assert downloader.download(session, candidate, tmp_path, refresh=True)["status"] == "unchanged"


def test_bounded_retries_and_sanitized_failure(tmp_path, candidate, monkeypatch) -> None:
    session = Mock()
    session.get.side_effect = requests.Timeout("private error details")
    sleep = Mock()
    monkeypatch.setattr(downloader.time, "sleep", sleep)
    row = downloader.download(session, candidate, tmp_path)
    assert row["status"] == "failed" and row["error"] == "Timeout"
    assert session.get.call_count == downloader.ATTEMPTS
    assert sleep.call_count == downloader.ATTEMPTS - 1
    assert not list(tmp_path.iterdir())


def test_http_failure_is_recorded(tmp_path, candidate) -> None:
    session = Mock()
    session.get.return_value = response(404)
    row = downloader.download(session, candidate, tmp_path)
    assert row["http_status"] == 404 and row["status"] == "failed"
    assert row["sha256"] is None
    session.get.assert_called_once()


@pytest.mark.parametrize("headers", [{}, {"Content-Length": "101"}])
def test_size_limit(tmp_path, candidate, monkeypatch, headers) -> None:
    monkeypatch.setattr(downloader, "MAX_BYTES", 100)
    session = Mock()
    session.get.return_value = response(200, b"x" * 101, **headers)
    row = downloader.download(session, candidate, tmp_path)
    assert "size limit" in row["error"]
    assert not list(tmp_path.iterdir())


def test_page_types_and_one_based_numbers(tmp_path: Path, candidate) -> None:
    path = tmp_path / candidate.filename
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((30, 40), "Visible text\n" * 20)
        pdf.new_page().insert_text((30, 40), "Cover")
        pdf.new_page()
        scan = pdf.new_page()
        pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 80), False)
        pixmap.clear_with(100)
        scan.insert_image(scan.rect, pixmap=pixmap, keep_proportion=False)
        assert inspect_page(pdf[1], Thresholds(4, 1))["text_class"] == "rich"
        pdf.save(path)
    row, pages = audit_document(candidate, path, Thresholds(), {})
    assert [p["page_number"] for p in pages] == [1, 2, 3, 4]
    assert row["text_rich_pages"] == 1 and row["sparse_text_pages"] == 3
    assert not pages[1]["likely_scanned"] and not pages[1]["blank_candidate"]
    assert pages[2]["blank_candidate"] and not pages[2]["likely_scanned"]
    assert pages[3]["likely_scanned"] and row["ocr_candidate_pages"] == [4]
    assert row["recommended_ingestion_status"] == "ocr_required"


def test_encrypted_document_needs_review(tmp_path, candidate) -> None:
    path = tmp_path / candidate.filename
    with pymupdf.open() as pdf:
        pdf.new_page()
        pdf.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256,
                 owner_pw="owner-fixture", user_pw="reader-fixture")
    row, pages = audit_document(candidate, path, Thresholds(), {})
    assert row["valid_pdf"] and row["encrypted"] and row["password_required"]
    assert row["recommended_ingestion_status"] == "manual_review"
    assert pages[0]["error"] == "PermissionError"


def test_collection_continues_and_records_failures(tmp_path, monkeypatch, pdf_bytes) -> None:
    import json

    registry = docs.load_manifest()[:2]
    monkeypatch.setattr(docs, "load_manifest", lambda: registry)
    monkeypatch.setattr(docs, "RAW", tmp_path / "raw")
    monkeypatch.setattr(docs, "REPORTS", tmp_path / "reports")
    session = MagicMock()
    session.__enter__.return_value = session
    session.get.side_effect = [response(403), response(200, pdf_bytes)]
    monkeypatch.setattr(requests, "Session", lambda: session)
    downloader.collect()
    report = json.loads((docs.REPORTS / "download_report.json").read_text())
    assert report["counts"] == {"failed": 1, "downloaded": 1}
    assert report["documents"][0]["http_status"] == 403
    assert report["documents"][1]["sha256"] == docs.sha256(docs.RAW / registry[1].filename)
