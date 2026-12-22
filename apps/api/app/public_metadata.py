"""Allowlisted institutional metadata for outbound prompts and API responses."""

from scripts.documents import Document

SCOPE_FIELDS = {
    "programme", "applicable_batches", "version_label", "curriculum_year",
    "effective_from", "effective_to", "academic_term",
}
SOURCE_FIELDS = SCOPE_FIELDS | {"document_id", "title", "document_type", "department", "publication_date"}
LIMITATIONS = {
    "btech_branch_transfer_eligibility_timing": (
        "The B.Tech ordinance does not establish a clear branch-transfer eligibility rule or deadline."),
    "btech_nss_makeup_rate": (
        "The historical B.Tech ordinance contains two conflicting NSS makeup statements. "
        "Confirm the applicable rate with Institute Academic Affairs."),
    "historical_regulation_applicability": (
        "The historical ordinance does not establish current applicability for a particular cohort."),
    "curriculum_coverage": (
        "Available curriculum evidence may omit course details such as credits, prerequisites and reading lists."),
    "hindi_ordinance_coverage": (
        "The Hindi wording and its equivalence to the English provisions remain unverified."),
    "handbook_club_coverage": (
        "The handbook evidence does not establish a complete list of technical clubs or their descriptions."),
}
CALENDAR_SCOPE = (
    "Use the calendar for its stated term. Confirm the applicable version with Institute Academic Affairs "
    "if the source version or scope is unclear."
)


def source_metadata(document: Document, *, fields=SOURCE_FIELDS, exclude_none=False) -> dict:
    return document.model_dump(mode="json", include=SOURCE_FIELDS & fields, exclude_none=exclude_none)


def limitation_ids(ids) -> list[str]:
    return [key for key in ids if key in LIMITATIONS]


def public_registry(registry: dict) -> dict:
    return {"limitations": [{"id": key, "limitation": LIMITATIONS[key]}
                            for key in limitation_ids(entry["id"] for entry in registry["limitations"])]}


def public_qualification_detail(key: str) -> str | None:
    if key.startswith("calendar_metadata:"):
        return CALENDAR_SCOPE
    return LIMITATIONS.get(key)


def source_warnings(item) -> list[str]:
    warnings = []
    if item.warnings:
        warnings.append("Consult the official PDF if the exact wording or table layout matters.")
    if item.document.metadata_verification_status != "verified":
        warnings.append("Confirm the source version and applicability if they affect your decision.")
    return warnings
