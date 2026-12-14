"""Read and validate the frozen corpus without running preprocessing."""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from scripts.documents import ROOT, Document, Manifest, sha256 as file_hash
from scripts.preprocessing.models import Chunk, CleanedPage
from scripts.preprocessing.tokenization import DIGEST, REVISION, count


def identity(value: object) -> str:
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(canonical.encode("utf-8")).hexdigest()


class CorpusError(ValueError):
    """Frozen input is missing or inconsistent."""


@dataclass(frozen=True)
class Corpus:
    specification: dict
    limitations: dict
    documents: dict[str, tuple[Document, str]]
    chunks: tuple[Chunk, ...]

    @property
    def snapshot_id(self) -> str:
        return identity(self.specification)

    @property
    def counts(self) -> dict[str, int]:
        return dict(Counter(chunk.strategy for chunk in self.chunks))


def validate_chunk(chunk: Chunk, document: Document, digest: str, strategy: str,
                   config: dict, pages: dict[tuple[str, int], CleanedPage]) -> None:
    if (chunk.document != document or chunk.sha256 != digest or chunk.strategy != strategy
            or chunk.config.model_dump() != config or not chunk.embedding_text.strip()):
        raise CorpusError("chunk metadata disagrees with the frozen input")
    # Keep the Phase 1 identity algorithm stable, including its JSON serialization.
    key = [document.document_id, digest, strategy, REVISION, config,
           [span.model_dump() for span in chunk.sources], chunk.embedding_text]
    if sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest() != chunk.chunk_id:
        raise CorpusError("deterministic chunk identity disagrees")
    if count(chunk.embedding_text) != chunk.token_count:
        raise CorpusError("recorded tokenizer count disagrees")

    pieces, methods, warnings = [], set(), set()
    for span in chunk.sources:
        page = pages[(document.document_id, span.page)]
        if page.status != "ready" or page.sha256 != digest:
            raise CorpusError("source page failed the Phase 1 gate")
        segment = page.segments[span.segment]
        if not segment.ready or span.end > len(segment.text):
            raise CorpusError("source segment failed the Phase 1 gate or has invalid offsets")
        if segment.review_units and tuple(chunk.pages) != segment.required_pages:
            raise CorpusError("reviewed continuation is missing required pages")
        pieces.append(segment.text[span.start:span.end])
        methods.add(segment.method)
        warnings.update(page.warnings)
    body = "\n\n".join(pieces)
    if chunk.embedding_text != body and not chunk.embedding_text.endswith("\n" + body):
        raise CorpusError("chunk text does not preserve its source slices")
    if chunk.methods != sorted(methods) or chunk.warnings != sorted(warnings):
        raise CorpusError("chunk provenance methods or warnings disagree with source pages")


def load_frozen_corpus(root: Path = ROOT) -> Corpus:
    """Fail closed on a missing artifact, incompatible baseline or malformed record."""
    baseline_path = "data/preprocessing_baseline.json"
    if not (root / baseline_path).is_file():
        raise CorpusError(f"Missing frozen baseline: {baseline_path}")
    baseline_bytes = (root / baseline_path).read_bytes()
    baseline = json.loads(baseline_bytes)
    config = baseline["preprocessing"]["config"]
    tokenizer = baseline["tokenizer"]
    if (baseline["schema_version"] != 1 or baseline["baseline"] != "phase-1.2-limited-development"
            or tokenizer["revision"] != REVISION or tokenizer["sha256"] != DIGEST
            or baseline["preprocessing"]["model_limit_tokens"] != 512):
        raise CorpusError("Unsupported frozen baseline or tokenizer")

    manifest_path = "data/manifest.json"
    cleaned_path = "data/processed/cleaned_pages.jsonl"
    chunk_paths = {s: f"data/processed/chunks_{s}.jsonl" for s in ("fixed", "structured")}
    expected_hashes = (baseline["input_evidence_sha256"] | baseline["output_sha256"]
                       | {tokenizer["path"]: DIGEST})
    parsed_paths = {manifest_path, cleaned_path, *chunk_paths.values()}
    if not parsed_paths <= expected_hashes.keys():
        raise CorpusError("Frozen baseline does not pin every required artifact")

    verified = {}
    for name, expected in expected_hashes.items():
        path = root / name
        if not path.is_file():
            raise CorpusError(f"Missing frozen artifact: {name}")
        if name in parsed_paths:
            verified[name] = path.read_bytes()
            actual = sha256(verified[name]).hexdigest()
        else:
            actual = file_hash(path)
        if actual != expected:
            raise CorpusError(f"Frozen artifact hash mismatch: {name}")

    manifest = Manifest.model_validate_json(verified[manifest_path]).root
    pdf_hashes = baseline["source_pdf_sha256_by_document_id"]
    if pdf_hashes.keys() != {d.document_id for d in manifest} or len(manifest) != baseline["corpus"]["pdfs"]:
        raise CorpusError("Manifest identities disagree with the frozen baseline")
    documents = {}
    for document in manifest:
        path = root / "data/raw_pdfs" / document.filename
        digest = pdf_hashes[document.document_id]
        if not path.is_file() or file_hash(path) != digest:
            raise CorpusError(f"Missing or changed source PDF: {document.document_id}")
        documents[document.document_id] = document, digest

    pages = {}
    for line in verified[cleaned_path].splitlines():
        page = CleanedPage.model_validate_json(line)
        key = (page.document_id, page.page)
        if key in pages or page.sha256 != documents[page.document_id][1]:
            raise CorpusError(f"Duplicate or mismatched cleaned page: {key}")
        pages[key] = page
    ready = {key for key, page in pages.items() if page.status == "ready"}
    if (len(pages) != baseline["corpus"]["physical_pages"]
            or len(ready) != baseline["corpus"]["usable_pages_per_strategy"]
            or sum(page.status == "review" for page in pages.values())
            != baseline["corpus"]["fully_quarantined_pages"]):
        raise CorpusError("Physical, usable or quarantined page counts disagree")

    chunks, seen = [], set()
    for strategy, name in chunk_paths.items():
        covered = set()
        lines = verified[name].splitlines()
        if len(lines) != baseline["corpus"][f"{strategy}_chunks"]:
            raise CorpusError(f"Unexpected {strategy} chunk count")
        for line_number, line in enumerate(lines, 1):
            try:
                chunk = Chunk.model_validate_json(line)
                document_id = chunk.document.document_id
                validate_chunk(chunk, *documents[document_id], strategy, config, pages)
                if chunk.chunk_id in seen:
                    raise CorpusError("duplicate chunk ID")
            except (ValueError, KeyError, IndexError) as exc:
                raise CorpusError(f"{name}:{line_number}: invalid frozen chunk ({type(exc).__name__})"
                                  f"{': ' + str(exc) if isinstance(exc, CorpusError) else ''}") from exc
            chunks.append(chunk)
            seen.add(chunk.chunk_id)
            covered.update((document_id, page) for page in chunk.pages)
        if covered != ready:
            raise CorpusError(f"{strategy} usable page coverage disagrees with the baseline")

    registry_path = baseline["coverage_registry"]
    if not (root / registry_path).is_file():
        raise CorpusError(f"Missing coverage registry: {registry_path}")
    registry_bytes = (root / registry_path).read_bytes()
    limitations = json.loads(registry_bytes)
    if limitations["schema_version"] != 1 or limitations["baseline"] != baseline["baseline"]:
        raise CorpusError("Coverage registry does not match the baseline")
    specification = {
        "format": 1,
        "baseline": baseline["baseline"],
        "preprocessing": baseline["preprocessing"],
        "hashes": expected_hashes | {
            baseline_path: sha256(baseline_bytes).hexdigest(),
            registry_path: sha256(registry_bytes).hexdigest(),
        },
        "pdf_hashes": pdf_hashes,
    }
    return Corpus(specification, limitations, documents, tuple(chunks))
