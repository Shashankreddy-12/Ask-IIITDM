"""Shared registry validation and local PDF checks for the collection tools."""
import hashlib
import json
import re
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import pymupdf
from pydantic import BaseModel, ConfigDict, Field, RootModel, field_validator, model_validator

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/manifest.json"
RAW = ROOT / "data/raw_pdfs"
REPORTS = ROOT / "data/processed"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def official_url(value: str) -> str:
    if not value.isascii() or "\\" in value or any(ord(c) <= 32 or ord(c) == 127 for c in value):
        raise ValueError("Use an encoded HTTPS URL")
    url = urlsplit(value)
    if url.scheme != "https" or not re.fullmatch(
        r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*iiitdm\.ac\.in(?::443)?",
        url.netloc, re.IGNORECASE,
    ):
        raise ValueError("Expected a public IIITDM HTTPS URL")
    return value


class Document(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    document_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    title: str = Field(min_length=1)
    document_type: Literal["curriculum", "ordinance", "circular", "calendar", "handbook", "faq"]
    programme: str | None
    department: str | None
    curriculum_year: int | None
    publication_date: date | None
    effective_from: date | None
    effective_to: date | None
    applicable_batches: list[str] | None
    academic_term: str | None
    version_label: str | None
    source_url: str
    filename: str
    metadata_verification_status: Literal["pending", "verified", "partial", "manual_review"]
    verification_notes: str | None = None

    _official = field_validator("source_url")(official_url)

    @field_validator("filename")
    @classmethod
    def safe_name(cls, name: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,119}\.pdf", name) or re.fullmatch(
            r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])\.pdf", name, re.IGNORECASE
        ):
            raise ValueError("Expected a safe local PDF filename")
        return name


class Manifest(RootModel[list[Document]]):
    @model_validator(mode="after")
    def unique_entries(self) -> "Manifest":
        if not self.root:
            raise ValueError("Empty manifest")
        for key in ("document_id", "filename"):
            if len({getattr(d, key).casefold() for d in self.root}) != len(self.root):
                raise ValueError(f"Duplicate {key}")
        return self


def load_manifest(path: Path = MANIFEST) -> list[Document]:
    return Manifest.model_validate_json(path.read_bytes()).root


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def valid_pdf(path: Path) -> bool:
    try:
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                return False
        with pymupdf.open(path) as pdf:
            return pdf.is_pdf and pdf.page_count > 0
    except (OSError, ValueError, RuntimeError, pymupdf.FileDataError):
        return False


def mark_duplicates(rows: list[dict]) -> dict[str, list[str]]:
    groups = defaultdict(list)
    for row in rows:
        if row["sha256"]:
            groups[row["sha256"]].append(row["document_id"])
    duplicates = {h: ids for h, ids in groups.items() if len(ids) > 1}
    for row in rows:
        row["duplicate_group"] = row["sha256"] if row["sha256"] in duplicates else None
    return duplicates


def write_json(path: Path, value: object) -> None:
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)
