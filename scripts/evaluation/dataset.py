"""Provisional labels, pinned source anchors and development/holdout checks."""

from collections import Counter
from difflib import SequenceMatcher
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import re
from typing import Literal
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, model_validator

from apps.api.app.retrieval.corpus import Corpus
from apps.api.app.retrieval.service import Digest, MetadataFilters, matches_filters
from scripts.documents import ROOT
from scripts.preprocessing.models import CleanedPage
from scripts.retrieval_diagnostics import Anchor

DATASET = ROOT / "eval/datasets/v1"
Split = Literal["development", "holdout"]
Category = Literal["direct", "paraphrase", "exact_term", "programme", "multi_page", "limitation"]
Behavior = Literal["answer", "abstain", "clarify", "present_conflict"]


class LabelModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Source(LabelModel):
    sha256: Digest
    pages: list[int] = Field(min_length=1)
    programme: str | None
    cohort: list[str] | None
    version: str | None
    curriculum_year: int | None
    term: str | None


class EvidenceAnchor(Anchor):
    model_config = ConfigDict(extra="forbid")
    document_id: str


class EvidenceUnit(LabelModel):
    id: str = Field(min_length=1)
    alternatives: list[list[EvidenceAnchor]] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_alternatives(self):
        if not all(self.alternatives):
            raise ValueError("Each evidence alternative requires an anchor.")
        return self


class Fact(LabelModel):
    id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    evidence: list[str] = Field(min_length=1)


class Case(LabelModel):
    id: str = Field(pattern=r"^P4-[DH][A-Z0-9]+$")
    split: Split
    category: Category
    query: str = Field(min_length=1)
    filters: MetadataFilters = Field(default_factory=MetadataFilters)
    diagnostic_id: str | None = None
    answerability: Literal["answerable", "conflicting", "withheld", "ambiguous"]
    expected_behavior: list[Behavior] = Field(min_length=1)
    reference_answer: str = Field(min_length=1)
    facts: list[Fact]
    evidence: list[EvidenceUnit]
    sources: dict[str, Source] = Field(min_length=1)
    limitations: list[str]
    target_keys: list[str] = Field(min_length=1)
    justification: str = Field(min_length=1)
    review: Literal["provisional", "independently_approved"]
    reviewer: str | None = None

    @model_validator(mode="after")
    def validate_label(self):
        allowed = {"answerable": {"answer"}, "conflicting": {"present_conflict"},
                   "withheld": {"abstain", "clarify"}, "ambiguous": {"clarify"}}[self.answerability]
        has_facts = self.answerability in {"answerable", "conflicting"}
        units = {unit.id for unit in self.evidence}
        fact_ids = {fact.id for fact in self.facts}
        if (not set(self.expected_behavior) <= allowed or has_facts != bool(self.facts)
                or has_facts != bool(units) or len(units) != len(self.evidence)
                or len(fact_ids) != len(self.facts)
                or {unit for fact in self.facts for unit in fact.evidence} != units):
            raise ValueError("Inconsistent answerability, facts or evidence units.")
        if len(self.target_keys) != len(set(self.target_keys)) or any(not key for key in self.target_keys):
            raise ValueError("Target keys must be nonempty and unique per case.")
        if self.review == "independently_approved" and not self.reviewer:
            raise ValueError("Independent approval requires a reviewer identifier.")
        if self.diagnostic_id and self.split != "development":
            raise ValueError("Earlier diagnostics belong in development.")
        return self


class Manifest(LabelModel):
    schema_version: Literal[1]
    version: str
    snapshot_id: Digest
    development_sha256: Digest
    holdout_sha256: Digest


def read_dataset(directory: Path = DATASET) -> tuple[Manifest, list[Case]]:
    manifest = Manifest.model_validate_json((directory / "manifest.json").read_bytes())
    cases = []
    for split in ("development", "holdout"):
        content = (directory / f"{split}.jsonl").read_bytes().replace(b"\r\n", b"\n")
        if sha256(content).hexdigest() != getattr(manifest, f"{split}_sha256"):
            raise ValueError(f"{split} checksum differs from the dataset manifest.")
        rows = [Case.model_validate_json(line) for line in content.splitlines()]
        if any(case.split != split for case in rows):
            raise ValueError(f"Unexpected split in {split}.jsonl.")
        cases.extend(rows)
    validate_splits(cases)
    return manifest, cases


def read_development(directory: Path = DATASET) -> tuple[Manifest, list[Case]]:
    """Check both file digests while withholding holdout labels from the experiment."""
    manifest = Manifest.model_validate_json((directory / "manifest.json").read_bytes())
    for split in ("holdout", "development"):
        content = (directory / f"{split}.jsonl").read_bytes().replace(b"\r\n", b"\n")
        if sha256(content).hexdigest() != getattr(manifest, f"{split}_sha256"):
            raise ValueError(f"{split} checksum differs from the dataset manifest.")
    cases = [Case.model_validate_json(line) for line in content.splitlines()]
    if len(cases) != 30 or any(case.split != "development" or case.review != "provisional" for case in cases):
        raise ValueError("Phase 5 requires all 30 provisional development cases.")
    validate_splits(cases)
    return manifest, cases


def normalize(text: str) -> str:
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold()))


def anchors(case: Case):
    return (anchor for unit in case.evidence for option in unit.alternatives for anchor in option)


def split_issues(cases: list[Case]) -> list[str]:
    issues = []
    for left, right in combinations(cases, 2):
        first, second = normalize(left.query), normalize(right.query)
        if first == second:
            issues.append(f"Exact duplicate question: {left.id}, {right.id}")
            continue
        if left.split == right.split:
            continue
        words_a, words_b = set(first.split()), set(second.split())
        jaccard = len(words_a & words_b) / len(words_a | words_b) if words_a or words_b else 0.0
        if jaccard >= 0.78 or SequenceMatcher(None, first, second, autojunk=False).ratio() >= 0.88:
            issues.append(f"Possible cross-split paraphrase: {left.id}, {right.id}")
        left_targets = set(left.target_keys) | {fact.id for fact in left.facts}
        right_targets = set(right.target_keys) | {fact.id for fact in right.facts}
        left_facts = {normalize(fact.text) for fact in left.facts}
        right_facts = {normalize(fact.text) for fact in right.facts}
        overlapping = any(
            ((a.document_id, a.page, a.segment) == (b.document_id, b.page, b.segment)
             and max(a.start, b.start) < min(a.end, b.end))
            or (len(normalize(a.anchor)) >= 25 and normalize(a.anchor) == normalize(b.anchor))
            for a in anchors(left) for b in anchors(right)
        )
        if left_targets & right_targets or left_facts & right_facts or overlapping:
            issues.append(f"Shared cross-split evidence or target: {left.id}, {right.id}")
    return issues


def validate_splits(cases: list[Case]) -> None:
    ids = Counter(case.id for case in cases)
    if any(count != 1 for count in ids.values()):
        raise ValueError("Duplicate question ID.")
    issues = split_issues(cases)
    if issues:
        raise ValueError("\n".join(issues))


def validate_sources(manifest: Manifest, cases: list[Case], corpus: Corpus, cleaned: bytes) -> None:
    if (manifest.snapshot_id != corpus.snapshot_id
            or sha256(cleaned).hexdigest() != corpus.specification["hashes"]["data/processed/cleaned_pages.jsonl"]):
        raise ValueError("Dataset requires the pinned frozen corpus.")
    pages = {(page.document_id, page.page): page
             for page in map(CleanedPage.model_validate_json, cleaned.splitlines())}
    registry = {row["id"]: row for row in corpus.limitations["limitations"]}
    for case in cases:
        if not set(case.limitations) <= registry.keys():
            raise ValueError(f"Unknown coverage limitation in {case.id}.")
        for limitation in case.limitations:
            if not any(src["document_id"] in case.sources and (
                src.get("scope") == "document"
                or set(src.get("pages", ())) & set(case.sources[src["document_id"]].pages)
            ) for src in registry[limitation]["sources"]):
                raise ValueError(f"Coverage limitation has no matching source in {case.id}.")
        for document_id, source in case.sources.items():
            document, digest = corpus.documents[document_id]
            if (source.sha256, source.programme, source.cohort, source.version, source.curriculum_year, source.term) != (
                digest, document.programme, document.applicable_batches,
                document.version_label, document.curriculum_year, document.academic_term,
            ) or source.pages != sorted(set(source.pages)) or any(
                (document_id, page) not in pages or pages[document_id, page].sha256 != digest
                for page in source.pages
            ):
                raise ValueError(f"Invalid scope or physical source in {case.id}/{document_id}.")
        for span in anchors(case):
            source = case.sources.get(span.document_id)
            if source is None or span.page not in source.pages:
                raise ValueError(f"Missing anchor source in {case.id}.")
            if not matches_filters(corpus.documents[span.document_id][0], case.filters):
                raise ValueError(f"Retrieval filters exclude an anchor source in {case.id}.")
            page = pages[span.document_id, span.page]
            if span.segment >= len(page.segments):
                raise ValueError(f"Unknown anchor segment in {case.id}.")
            segment = page.segments[span.segment]
            if (page.status != "ready" or not segment.ready or span.end > len(segment.text)
                    or segment.text[span.start:span.end] != span.anchor):
                raise ValueError(f"Evidence anchor mismatch in {case.id}.")


def select_cases(cases: list[Case], split: Split, *, final_holdout: bool = False) -> list[Case]:
    selected = [case for case in cases if case.split == split]
    if split == "holdout" and (not final_holdout or not selected
                              or any(case.review != "independently_approved" for case in selected)):
        raise ValueError("Holdout runs require explicit final access and independently approved labels.")
    return selected
