"""Opt-in extractive answer candidate over caller-supplied, admitted evidence."""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from apps.api.app.answering.contracts import AnswerRequest, Citation, GenerationSettings, Qualification
from apps.api.app.answering.coverage import CLARIFY, CURRENT_UNKNOWN, EMPTY, NSS, assess_coverage
from apps.api.app.answering.generation import Completion, Generator
from apps.api.app.answering.public_context import public_qualifications
from apps.api.app.answering.validation import INLINE_ID, _unique_fields, resolve_citations
from apps.api.app.public_metadata import public_registry, source_metadata
from apps.api.app.retrieval.service import Evidence, RetrievalResult, matches_filters
from scripts.preprocessing.models import Chunk, CleanedPage

PROMPT = Path(__file__).with_name("reliable_answer_prompt.txt").read_text(encoding="utf-8").strip()
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")
TERM = re.compile(
    r"\b(jan(?:uary)?|jul(?:y)?|aug(?:ust)?)\s*[-–—/]\s*(may|nov(?:ember)?|dec(?:ember)?)\s+(20\d{2})\b",
    re.IGNORECASE,
)
COHORT = re.compile(r"\b(?:(20\d{2})\s+(?:intake|batch|cohort)|(?:intake|batch|cohort)\s+(?:of\s+)?(20\d{2}))\b", re.I)
PROGRAMME = re.compile(r"\b(?:b[.\s-]*tech|dual[\s-]+degree)\b", re.I)
CSE = re.compile(r"\b(?:CSE|Computer Science and Engineering)\b(?:\s*(\(AI\)|with (?:a )?major in "
                 r"(?:artificial intelligence|AI)\b))?", re.I)
BATCH_YEAR = re.compile(r"\b20\d{2}\b")
COURSE_CODE = re.compile(r"\b\d{2}[A-Z]{2}\d{4}\b", re.I)
CURRENT = re.compile(r"\b(current(?:ly)?|latest|today|this year|still|now|my (?:batch|cohort))\b", re.I)
NSS_FOUR = re.compile(r"\b(?:each\s+(?:NCC\s*/\s*)?)?NSS\b[^.!?]{0,80}\bfour NSO classes\b", re.I)
NSS_TWO = re.compile(r"\b(?:(?:an\s+)?NSO\s*/\s*)?NSS\b[^.!?]{0,80}\btwo classes for each class missed\b", re.I)


class CandidateError(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Selection(StrictModel):
    evidence_id: str = Field(pattern=r"^S[1-9][0-9]*$")
    excerpt_id: str = Field(pattern=r"^E[1-9][0-9]*$")
    quote: str = Field(min_length=1, max_length=8192)


class DraftClaim(StrictModel):
    part_id: str = Field(pattern=r"^P[1-9][0-9]*$")
    text: str = Field(min_length=1, max_length=8192)
    support: Selection


class CandidateDraft(StrictModel):
    disposition: Literal["respond", "clarify"]
    claims: list[DraftClaim] = Field(max_length=24)
    missing_parts: list[str] = Field(max_length=12)


class Excerpt(StrictModel):
    excerpt_id: str
    evidence_id: str
    document_id: str
    document_sha256: str
    page: int
    segment: int
    start: int
    end: int
    quote: str


class VerifiedClaim(StrictModel):
    part_id: str | None
    text: str
    support: Excerpt


class CandidateAnswer(StrictModel):
    status: Literal["answered", "partially_answered", "insufficient_evidence",
                    "conflicting_evidence", "needs_clarification"]
    answer: str
    claims: list[VerifiedClaim]
    citations: list[Citation]
    qualifications: list[Qualification]
    missing_parts: list[str]
    decision_code: str


@dataclass(frozen=True)
class Scope:
    term: tuple[str, str, str] | None
    programme: str | None
    cse_variant: str | None
    cohort: str | None


def unique(values):
    distinct = set(values)
    return next(iter(distinct)) if len(distinct) == 1 else None


def terms(text):
    return [(m[1][:3].lower(), m[2][:3].lower(), m[3]) for m in TERM.finditer(text)]


def programmes(text):
    return ["dual" if value.lower().startswith("dual") else "btech" for value in PROGRAMME.findall(text)]


def cse_variant(text):
    return unique("cse-ai" if match[1] else "cse" for match in CSE.finditer(text))


def cohort_match(batches, cohort):
    if not batches or cohort is None:
        return None
    if cohort in batches:
        return True
    if not BATCH_YEAR.fullmatch(cohort):
        return None
    matches = []
    for batch in batches:
        included, _, excluded = batch.casefold().partition(" except ")
        years = BATCH_YEAR.findall(included)
        if cohort in BATCH_YEAR.findall(excluded):
            matches.append(False)
        elif years or included.startswith("all "):
            matches.append(cohort in years or included.startswith("all "))
    return any(matches) if matches else None


def requested_scope(request):
    filters = request.filters
    programme_text = filters.programme or request.query
    return Scope(unique(terms(filters.academic_term or request.query)),
                 unique(programmes(programme_text)), cse_variant(programme_text),
                 filters.cohort or unique(a or b for a, b in COHORT.findall(request.query)))


def compatible(document, request, scope):
    programme = unique(programmes(document.programme or ""))
    variant = cse_variant(document.programme or "")
    term = unique(terms(document.academic_term or ""))
    return (matches_filters(document, request.filters)
            and not (scope.term and term and scope.term != term)
            and not (scope.programme and programme and scope.programme != programme)
            and not (scope.cse_variant and variant and scope.cse_variant != variant)
            and cohort_match(document.applicable_batches, scope.cohort) is not False)


def establishes_current_scope(document, scope, historical, as_of):
    scoped_batches = [label for label in document.applicable_batches or [] if not label.casefold().startswith("all ")]
    return (as_of is not None and cohort_match(scoped_batches, scope.cohort) is True
            and document.document_id not in historical and document.metadata_verification_status == "verified"
            and document.effective_from is not None and document.effective_from <= as_of
            and (document.effective_to is None or as_of <= document.effective_to))


def units(text, *, table):
    """Yield complete cleaned rows or conservative sentence units with character offsets."""
    breaks = re.finditer(r"\n", text) if table else SENTENCE_BREAK.finditer(text)
    start = 0
    for boundary in breaks:
        yield start, boundary.start()
        start = boundary.end()
    yield start, len(text)


class FrozenSources:
    def __init__(self, corpus, cleaned):
        if sha256(cleaned).hexdigest() != corpus.specification["hashes"]["data/processed/cleaned_pages.jsonl"]:
            raise CandidateError("cleaned_source_receipt_mismatch")
        self.corpus = corpus
        self.chunks = {item.chunk_id: item for item in corpus.chunks}
        self.pages = {(p.document_id, p.page): p for p in map(CleanedPage.model_validate_json, cleaned.splitlines())}

    def excerpts(self, request, retrieval, admitted):
        if (retrieval.snapshot_id != self.corpus.snapshot_id or retrieval.limitations != self.corpus.limitations
                or retrieval.strategy != request.strategy or retrieval.filters != request.filters
                or request.configuration_id not in (None, retrieval.configuration_id)):
            raise CandidateError("retrieval_context_identity_mismatch")
        offered = {item.chunk_id: item for item in retrieval.results}
        excerpts = {}
        previous_rank = 0
        for index, (key, item) in enumerate(admitted.items(), 1):
            chunk = self.chunks.get(item.chunk_id)
            if (key != f"S{index}" or item.rank <= previous_rank or item != offered.get(item.chunk_id)
                    or chunk is None or chunk.strategy != request.strategy
                    or item.model_dump(include=set(Chunk.model_fields)) != chunk.model_dump()):
                raise CandidateError("admitted_source_provenance_mismatch")
            previous_rank = item.rank
            for span in item.sources:
                page = self.pages[item.document.document_id, span.page]
                segment = page.segments[span.segment]
                if page.status != "ready" or not segment.ready or page.sha256 != item.sha256:
                    raise CandidateError("ineligible_source_span")
                for start, end in units(segment.text, table=segment.kind == "table"):
                    original = segment.text[start:end]
                    quote = original.strip()
                    left = start + len(original) - len(original.lstrip())
                    right = left + len(quote)
                    if quote and span.start <= left < right <= span.end and not INLINE_ID.search(quote):
                        excerpt_id = f"E{len(excerpts) + 1}"
                        excerpts[excerpt_id] = Excerpt(
                            excerpt_id=excerpt_id, evidence_id=key, document_id=item.document.document_id,
                            document_sha256=item.sha256, page=span.page, segment=span.segment,
                            start=left, end=right, quote=quote,
                        )
        return excerpts


def question_parts(query, parts):
    """Assign stable IDs to caller-declared fragments of the actual question."""
    parts = (query,) if parts is None else tuple(parts)
    if not 1 <= len(parts) <= 12 or len(parts) != len(set(parts)) or any(
        not part.strip() or part not in query for part in parts
    ):
        raise CandidateError("invalid_question_parts")
    return {f"P{i}": part for i, part in enumerate(parts, 1)}


def parse_draft(completion: Completion, draft_type=CandidateDraft):
    if completion.finish_reason != "stop" or not isinstance(completion.content, str):
        raise CandidateError("incomplete_candidate_output")
    try:
        return draft_type.model_validate(json.loads(completion.content, object_pairs_hook=_unique_fields))
    except (ValueError, ValidationError):
        raise CandidateError("malformed_candidate_output") from None


def validate_draft(draft, parts, excerpts, admitted, request, scope, coverage, as_of, *, needs_current=None):
    if needs_current is None:
        needs_current = bool(CURRENT.search(request.query))
    missing = set(draft.missing_parts)
    answered = {claim.part_id for claim in draft.claims}
    if (missing & answered or missing | answered != parts.keys() or len(missing) != len(draft.missing_parts)
            or (draft.disposition == "clarify" and answered)):
        raise CandidateError("incomplete_part_coverage")
    verified = []
    seen = set()
    whole_codes = {code.upper() for code in COURSE_CODE.findall(request.query)}
    for claim in draft.claims:
        key = (claim.part_id, claim.support.excerpt_id)
        if key in seen:
            raise CandidateError("duplicate_claim")
        seen.add(key)
        excerpt = excerpts.get(claim.support.excerpt_id)
        if excerpt is None or claim.support.evidence_id not in admitted or excerpt.evidence_id != claim.support.evidence_id:
            raise CandidateError("unknown_or_mismatched_evidence")
        if claim.support.quote != excerpt.quote:
            raise CandidateError("quotation_mismatch")
        if claim.text != excerpt.quote:
            raise CandidateError("claim_is_not_exact_excerpt")
        item = admitted[excerpt.evidence_id]
        if not compatible(item.document, request, scope):
            raise CandidateError("citation_scope_mismatch")
        codes = {c.upper() for c in COURSE_CODE.findall(parts[claim.part_id])} or whole_codes
        if codes and not codes.intersection(c.upper() for c in COURSE_CODE.findall(excerpt.quote)):
            raise CandidateError("requested_identifier_absent")
        if needs_current and not establishes_current_scope(
            item.document, scope, coverage.historical_documents, as_of
        ):
            raise CandidateError("current_applicability_unverified")
        verified.append(VerifiedClaim(part_id=claim.part_id, text=excerpt.quote, support=excerpt))
    return verified


def nss_conflict_claims(excerpts, admitted, registry, request, scope):
    entry = next((item for item in registry["limitations"] if item["id"] == NSS), None)
    if entry is None:
        return []
    scoped = [
        excerpt for excerpt in excerpts.values()
        if NSS in admitted[excerpt.evidence_id].limitation_ids
        and compatible(admitted[excerpt.evidence_id].document, request, scope)
        and any(source["document_id"] == excerpt.document_id and excerpt.page in source.get("pages", ())
                for source in entry["sources"])
    ]
    claims = []
    for pattern in (NSS_FOUR, NSS_TWO):
        for excerpt in scoped:
            match = pattern.search(excerpt.quote)
            if match:
                support = excerpt.model_copy(update={"start": excerpt.start + match.start(),
                                                      "end": excerpt.start + match.end(), "quote": match[0]})
                claims.append(VerifiedClaim(part_id=None, text=match[0], support=support))
                break
    return claims if len(claims) == 2 else []


def render(status, text, verified, admitted, qualifications, missing, reason, historical=(), questions=None):
    lines = [text] if text else []
    ids = list(dict.fromkeys(claim.support.evidence_id for claim in verified))
    if historical and any(admitted[key].document.document_id in historical for key in ids):
        lines.append("The cited ordinance is historical. Its current applicability is unverified.")
    lines.extend(dict.fromkeys(f"“{claim.text}” [{claim.support.evidence_id}]" for claim in verified))
    if missing and verified and questions:
        lines.append("Verified excerpts were unavailable for: " + ", ".join(questions[key] for key in missing))
    return CandidateAnswer(status=status, answer="\n\n".join(lines), claims=verified,
                           citations=resolve_citations(ids, admitted), qualifications=public_qualifications(qualifications),
                           missing_parts=missing, decision_code=reason)


def candidate_guard(request, retrieval, admitted, questions, excerpts, coverage, scope, as_of, *, needs_current):
    qualifications = coverage.qualifications
    decision = coverage.decision
    if decision and decision.status == "conflicting_evidence":
        claims = nss_conflict_claims(excerpts, admitted, retrieval.limitations, request, scope)
        text = ("The historical ordinance contains conflicting NSS makeup statements."
                if claims else "The coverage registry flags conflicting NSS makeup rules. "
                "The admitted evidence does not contain both statements.")
        return render(decision.status, text + " Confirm the applicable rate with Institute Academic Affairs.",
                      claims, admitted, qualifications, [], "registry_conflict_with_spans" if claims else
                      "registry_conflict_without_spans")
    if decision is not None and decision.answer != CURRENT_UNKNOWN:
        return render(decision.status, decision.answer, [], admitted, qualifications, list(questions), "coverage_guard")
    if needs_current and (
        re.search(r"\bhistorical\b", request.query, re.I)
        or not any(establishes_current_scope(item.document, scope, coverage.historical_documents, as_of)
                   and compatible(item.document, request, scope) for item in admitted.values())
    ):
        return render("insufficient_evidence", "The admitted sources do not establish current applicability for "
                      "the requested cohort.", [], admitted, qualifications, list(questions), "current_scope_unverified")
    if not excerpts:
        return render("insufficient_evidence", EMPTY, [], admitted, qualifications, list(questions), "no_complete_excerpts")


def finish_candidate(draft, request, admitted, questions, excerpts, coverage, scope, as_of, *, needs_current):
    claims = validate_draft(draft, questions, excerpts, admitted, request, scope, coverage, as_of,
                            needs_current=needs_current)
    missing = [key for key in questions if key in draft.missing_parts]
    if not claims:
        status, text = ("needs_clarification", CLARIFY) if draft.disposition == "clarify" else ("insufficient_evidence", EMPTY)
        return render(status, text, [], admitted, coverage.qualifications, missing, "candidate_missing_information")
    return render("partially_answered" if missing else "answered", "", claims, admitted, coverage.qualifications,
                  missing, "validated_excerpts", coverage.historical_documents, questions)


def run_candidate(request: AnswerRequest, retrieval: RetrievalResult, admitted: dict[str, Evidence],
                  sources: FrozenSources, generator: Generator, *, parts=None, as_of: date | None = None):
    """Preserve the Phase 7B.1 reference contract and its guard behavior."""
    questions = question_parts(request.query, parts)
    excerpts = sources.excerpts(request, retrieval, admitted)
    coverage = assess_coverage(request, retrieval, admitted)
    scope = requested_scope(request)
    needs_current = bool(CURRENT.search(request.query))
    decision = candidate_guard(request, retrieval, admitted, questions, excerpts, coverage, scope, as_of,
                               needs_current=needs_current)
    if decision is not None:
        return decision
    payload = {
        "question": request.query, "parts": questions, "scope_filters": request.filters.model_dump(exclude_none=True),
        "coverage_registry": public_registry(retrieval.limitations),
        "sources": {key: source_metadata(item.document) for key, item in admitted.items()},
        "excerpts": [excerpt.model_dump() for excerpt in excerpts.values()],
    }
    completion = generator.generate(
        [{"role": "system", "content": PROMPT}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        CandidateDraft.model_json_schema(), GenerationSettings(),
    )
    return finish_candidate(parse_draft(completion), request, admitted, questions, excerpts, coverage, scope, as_of,
                            needs_current=needs_current)
