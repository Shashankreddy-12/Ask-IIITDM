"""Collect validated public PDFs sequentially. Run from the root with -m scripts.download_documents."""
import argparse
import json
import shutil
import tempfile
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin

import requests

if __package__:
    from . import documents as docs
else:
    import documents as docs

MAX_BYTES = 64 * 1024 * 1024
MAX_REDIRECTS = 5
ATTEMPTS = 3
TIMEOUT = (6, 30)
TRANSIENT = {408, 429, 500, 502, 503, 504}


class DownloadError(Exception):
    """Only fixed, safe messages may be included in the reports."""


def preserve_version(path: Path, digest: str) -> None:
    """Keep the old bytes locally when a validated refresh changes a document."""
    versions = path.parent / ".versions"
    versions.mkdir(exist_ok=True)
    archive = versions / f"{digest}.pdf"
    if not archive.exists():
        with tempfile.NamedTemporaryFile(dir=versions, suffix=".part", delete=False) as tmp:
            staging = Path(tmp.name)
        try:
            shutil.copyfile(path, staging)
            if docs.sha256(staging) != digest:
                raise DownloadError("Previous version changed during refresh")
            staging.replace(archive)
        finally:
            staging.unlink(missing_ok=True)
    elif docs.sha256(archive) != digest:
        raise DownloadError("Previous version archive mismatch")


def fetch(session: requests.Session, source: str, temporary: Path, result: dict) -> None:
    url = docs.official_url(source)
    for hop in range(MAX_REDIRECTS + 1):
        result.update(final_url=url, http_status=None)
        with session.get(url, stream=True, timeout=TIMEOUT, allow_redirects=False, verify=True) as response:
            status = response.status_code
            result["http_status"] = status
            if status in {301, 302, 303, 307, 308}:
                location = response.headers.get("Location")
                if not location or hop == MAX_REDIRECTS:
                    raise DownloadError("Missing destination or too many redirects")
                try:
                    url = docs.official_url(urljoin(url, location))
                except ValueError:
                    raise DownloadError("Rejected redirect destination") from None
                continue
            if status != 200:
                raise DownloadError(f"HTTP {status}")
            length = response.headers.get("Content-Length")
            if length and length.isdecimal() and int(length) > MAX_BYTES:
                raise DownloadError("File size limit exceeded")
            size = 0
            with temporary.open("wb") as output:
                for block in response.iter_content(65536):
                    size += len(block)
                    if size > MAX_BYTES:
                        raise DownloadError("File size limit exceeded")
                    output.write(block)
            if length and length.isdecimal() and not response.headers.get("Content-Encoding"):
                if size != int(length):
                    raise DownloadError("Incomplete response")
            if not docs.valid_pdf(temporary):
                raise DownloadError("Invalid PDF signature or unreadable document")
            return


def download(session: requests.Session, doc: docs.Document, directory: Path,
             refresh: bool = False, previous: dict | None = None) -> dict:
    target = directory / doc.filename
    row = dict(document_id=doc.document_id, filename=doc.filename, source_url=doc.source_url,
               final_url=None, http_status=None, size_bytes=None, sha256=None, downloaded_at=None,
               checked_at=docs.utc_now(), status="failed", attempts=0, error=None)
    temporary = None
    try:
        if target.is_symlink():
            raise DownloadError("Refusing a symbolic link")
        if docs.valid_pdf(target):
            row.update(sha256=docs.sha256(target), size_bytes=target.stat().st_size)
            if previous and previous["sha256"] == row["sha256"] and previous["source_url"] == doc.source_url:
                for key in ("downloaded_at", "final_url", "http_status"):
                    row[key] = previous.get(key)
            if not refresh:
                row["status"] = "skipped"
                return row
        with tempfile.NamedTemporaryFile(dir=directory, suffix=".part", delete=False) as tmp:
            temporary = Path(tmp.name)
        for attempt in range(1, ATTEMPTS + 1):
            row["attempts"] = attempt
            try:
                fetch(session, doc.source_url, temporary, row)
                break
            except (requests.RequestException, DownloadError) as exc:
                retry = isinstance(exc, (requests.Timeout, requests.ConnectionError,
                                         requests.exceptions.ChunkedEncodingError))
                if isinstance(exc, requests.exceptions.SSLError):
                    retry = False
                if attempt == ATTEMPTS or not (retry or row["http_status"] in TRANSIENT):
                    raise
                time.sleep(2 ** (attempt - 1))
        digest = docs.sha256(temporary)
        size = temporary.stat().st_size
        if digest == row["sha256"]:
            row["status"] = "unchanged"
        else:
            if row["sha256"]:
                preserve_version(target, row["sha256"])
            temporary.replace(target)
            row.update(status="refreshed" if row["sha256"] else "downloaded",
                       size_bytes=size, sha256=digest)
        row["downloaded_at"] = docs.utc_now()
    except (DownloadError, OSError, ValueError, requests.RequestException) as exc:
        row["error"] = str(exc) if isinstance(exc, DownloadError) else type(exc).__name__
        if row["sha256"]:
            row["status"] = "failed_preserved"
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return row


def collect(refresh: bool = False) -> None:
    manifest = docs.load_manifest()
    docs.RAW.mkdir(parents=True, exist_ok=True)
    docs.REPORTS.mkdir(parents=True, exist_ok=True)
    report = docs.REPORTS / "download_report.json"
    old = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
    previous = {r["document_id"]: r for r in old.get("documents", [])}
    run = {"started_at": docs.utc_now(), "refresh": refresh, "documents": []}
    rows = run["documents"]
    with requests.Session() as session:
        session.trust_env = False  # Do not send credentials from local netrc files.
        session.headers["User-Agent"] = "Ask-IIITDM/0.1 (public academic PDF collection)"
        for doc in manifest:
            row = download(session, doc, docs.RAW, refresh, previous.get(doc.document_id))
            rows.append(row)
            print(doc.document_id, row["status"], row["error"] or "", flush=True)
    run["duplicate_groups"] = docs.mark_duplicates(rows)
    run["counts"] = dict(Counter(r["status"] for r in rows))
    run["finished_at"] = docs.utc_now()
    docs.write_json(report, run)
    with (docs.REPORTS / "download_history.jsonl").open("a", encoding="utf-8") as history:
        history.write(json.dumps(run) + "\n")
    print(run["counts"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Fetch again and compare SHA-256")
    collect(parser.parse_args().refresh)
