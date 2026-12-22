"""Render development-only human review worksheets from the pinned Phase 7A packet."""

from argparse import ArgumentParser
from html import escape
from pathlib import Path
import re

from scripts.audit_reliable_answer import PACKET, PACKET_SHA256
from scripts.evaluate import LOCAL_OUTPUT, output_path
from scripts.evaluate_reranking import verified_trace
from scripts.evaluation.dataset import read_development

DEFAULT_DIR = LOCAL_OUTPUT / "phase10.1-review"
ORACLE_IDS = {"P4-DD01@oracle", "P4-DE01@oracle"}
SOURCE_SCOPE = ("programme", "applicable_batches", "version_label", "curriculum_year", "academic_term",
                "effective_from", "effective_to")


def text(value):
    return re.sub(r"([\\`*_\[\]|])", r"\\\1", escape(str(value), quote=False))


def quote(value):
    return "\n".join(f"> {text(line)}" if line else ">" for line in value.split("\n"))


def fields(values):
    return " · ".join(f"{key.replace('_', ' ')} = {text(', '.join(map(str, value)) if isinstance(value, list) else value)}"
                     for key, value in values.items() if value is not None)


def scope(document):
    return fields({key: document.get(key) for key in SOURCE_SCOPE}) or "Scope metadata unspecified."


def physical_pages(pages):
    return ", ".join(str(page) for page in pages)


def source_line(document, pages):
    return (f"**{text(document['title'])}** (`{document['document_id']}`) · physical PDF pages "
            f"{physical_pages(pages)} · [Official PDF](<{document['source_url']}>)")


def excerpts(spans):
    return "\n\n".join(
        f"`{span['document_id']}` · physical PDF page {span['page']}, cleaned segment {span['segment']}, "
        f"offsets `[{span['start']}:{span['end']})` · {text(span['method'])}\n\n{quote(span['text'])}"
        for span in spans
    )


def header(title, packet):
    return [f"# {title}",
            f"Development labels `{packet['identity']['dataset_version']}` · "
            f"development SHA-256 `{packet['identity']['dataset_sha256']}` · packet SHA-256 `{PACKET_SHA256}`",
            "PDF page numbers count from the front of the file. Missing scope metadata is unknown. "
            "Links identify the recorded source. Use the frozen copy for byte and excerpt comparison. "
            "See the [reviewer guide](../../../eval/reports/phase10.1-review-readiness.md#reviewer-guide) for verdicts and submission.",
            "Reviewer ID and review date: ____________________"]


def case_intro(case):
    return [quote(case["question"]),
            f"**Metadata filters** · {fields(case['scope_filters']) or 'None selected. Apply the scope stated in the question.'}",
            f"**Provisional answerability** · {text(case['answerability'])}  \n"
            f"**Proposed handling** · {text(', '.join(case['expected_behavior']))}"]


def facts(case):
    return "\n".join(f"- `{fact['id']}` · {text(fact['text'])} · evidence `{', '.join(fact['evidence'])}`"
                     for fact in case["required_facts"]) or "No positive required facts in this provisional label."


def label_worksheet(packet):
    limits = {row["id"]: row for row in packet["coverage_registry"]["limitations"]}
    blocks = header("Development label review · 30 cases", packet)
    blocks.append("Review the proposed references and labels before opening the answer worksheet. "
                  "A blank verdict is unjudged. Treat corrections as proposals pending separate approval.")
    for row in packet["records"].values():
        if row["cohort"] != "regular_development":
            continue
        case = row["case"]
        blocks.extend([f"## {case['case_id']}", *case_intro(case), "**Provisional reference answer**",
                       quote(case["provisional_reference_answer"]), "**Required facts**", facts(case),
                       "**Source references and recorded scope**"])
        for source in case["sources"].values():
            doc, label_scope = source["document"], source["label_scope"]
            blocks.extend([source_line(doc, label_scope["pages"]),
                           f"Manifest scope · {scope(doc)}  \n"
                           f"Label scope and provenance · {fields(label_scope)}"])
            if doc.get("verification_notes"):
                blocks.append(f"Source note · {text(doc['verification_notes'])}")
            blocks.append("\n".join(
                f"- PDF page {page['page']} · {text(page['status'])}"
                + (f" · {text(' / '.join(page['warnings']))}" if page['warnings'] else "")
                for page in source["physical_pages"]))
        blocks.append("**Case limitations**")
        blocks.append("\n".join(f"- `{key}` · {text(limits[key]['limitation'])}" for key in case["limitations"])
                      or "None assigned by the provisional label. Check the source and page notes above.")
        blocks.append("**Expected evidence units and alternatives**")
        blocks.append("Each alternative is a complete set of spans for its unit. Different alternatives are optional routes to the same fact."
                      if case["expected_evidence"] else "No positive evidence units are assigned. Review the source gap or applicability.")
        for unit in case["expected_evidence"]:
            for number, spans in enumerate(unit["alternatives"], 1):
                blocks.extend([f"`{unit['id']}` · alternative {number}", excerpts(spans)])
        blocks.append("**Verdict** (approved / correction required / rejected / unjudged): ____________________  \n"
                      "**Proposed changes and rationale** (facts, evidence units, handling or scope): ____________________  \n"
                      "**Supporting source** (official URL or document ID, version, physical page, passage and applicability): ____________________")
    return "\n\n".join(blocks) + "\n"


def answer_worksheet(packet):
    blocks = header("Archived semantic answer review · 30 regular and two oracle records", packet)
    blocks.extend([f"Original archive SHA-256 `{packet['identity']['run_sha256']}`.",
                   "Check expected facts and their source anchors in the label worksheet. Record scope disputes and "
                   "freeze your independent judgments before comparing with earlier reviews. An oracle received supplied evidence. "
                   "Complete the regular cohort before its oracle controls."])
    for cohort, title in (("regular_development", "Regular development"), ("oracle", "Oracle controls")):
        blocks.append(f"## {title}")
        for row in packet["records"].values():
            if row["cohort"] != cohort:
                continue
            case = row["case"]
            blocks.extend([f"### {row['review_id']}", *case_intro(case),
                           f"[Case label, source limitations and expected evidence](label-review.md#{case['case_id'].lower()})",
                           "**Required facts**", facts(case)])
            response = row["response"]
            if response is None:
                failure = row["technical_failure"]
                blocks.append(f"**Technical failure** · {text(failure['stage'])}" if failure else "**No archived response**")
                continue
            blocks.extend([f"**Archived response** · `{response['status']}`",
                           quote(response["answer"]) if response["answer"] else "No answer text returned."])
            if response["qualifications"]:
                blocks.append("**Qualifications included with the archived response**\n\n"
                              + "\n".join(f"- {text(item['detail'])}" for item in response["qualifications"]))
            cited_spans = {}
            blocks.append("**Actual cited evidence**")
            if not row["resolved_citations"]:
                blocks.append("The response returned no citations.")
            for entry in row["resolved_citations"]:
                item = entry["resolved"]
                cited_spans[item["evidence_id"]] = entry["exact_cited_spans"]
                blocks.extend([f"`{item['evidence_id']}` · {source_line(item, item['pages'])}  \n{scope(item)}",
                               excerpts(entry["exact_cited_spans"])])
                blocks.extend(f"Source note · {text(note)}" for note in item["warnings"])
            for key, admitted in row["admitted_sources"].items():
                chunk = admitted["chunk"]
                spans = admitted["exact_source_spans"]
                if key not in cited_spans:
                    blocks.extend([f"Other admitted evidence `{key}` · {source_line(chunk['document'], chunk['pages'])}  \n"
                                   f"{scope(chunk['document'])}", excerpts(spans)])
                    blocks.extend(f"Source note · {text(note)}" for note in chunk["warnings"])
                displayed_spans = cited_spans.get(key, spans)
                displayed_text = "\n\n".join(span["text"] for span in displayed_spans)
                if chunk["embedding_text"] != displayed_text:
                    blocks.extend([f"**Full admitted text `{key}`** · Text supplied to the answerer.",
                                   quote(chunk["embedding_text"])])
            blocks.append("**Draft claim and qualification inventory** · Confirm, split, join or add entries and associations as needed.")
            if not row["draft_claim_inventory"]:
                blocks.append("No draft entries. Confirm whether the response makes a material claim.")
            for claim in row["draft_claim_inventory"]:
                refs = ", ".join(dict.fromkeys(link["id"] for link in claim["citation_links"])) or "none"
                blocks.extend([f"`{claim['id']}` · proposed citation links: {refs}", quote(claim["text"]),
                               "Grounding verdict and source rationale: ____________________  \n"
                               "Citation verdict per linked ID and rationale: ____________________"])
            blocks.append("**Correctness**: ____________________  \n"
                          "**Completeness** (status by fact ID): ____________________  \n"
                          "**Programme, cohort and term** (status and evidence for each applicable dimension): ____________________  \n"
                          "**Abstention, conflict or clarification handling**: ____________________  \n"
                          "**Claim inventory checked in full?**: ____________________  \n"
                          "**Additional claims, source uncertainty and notes**: ____________________")
    return "\n\n".join(blocks) + "\n"


def load_packet():
    manifest, cases = read_development()
    packet = verified_trace(PACKET, PACKET_SHA256)
    regular = {case.id for case in cases}
    if (packet["identity"]["split"] != "development" or packet["dataset_manifest"] != manifest.model_dump(mode="json")
            or packet["records"].keys() != regular | ORACLE_IDS):
        raise ValueError("Review packet must bind the pinned development labels and both oracle records.")
    for key, row in packet["records"].items():
        case_id, _, oracle = key.partition("@")
        if (case_id not in regular or row["case"]["case_id"] != case_id or row["review_id"] != key
                or row["cohort"] != ("oracle" if oracle else "regular_development")
                or row["review_status"] != "not_submitted"):
            raise ValueError("Review record does not match its unjudged development or oracle identity.")
    return packet


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_DIR)
    args = parser.parse_args(argv)
    try:
        directory = output_path(args.output_dir)
        # The worksheet links use the standard data/processed/<review-directory> layout.
        if directory.parent != LOCAL_OUTPUT.resolve():
            raise ValueError("Place the worksheets in a fresh folder directly under data/processed.")
        packet = load_packet()
        outputs = {"label-review.md": label_worksheet(packet), "answer-review.md": answer_worksheet(packet)}
        directory.mkdir()
        for name, markdown in outputs.items():
            with (directory / name).open("x", encoding="utf-8", newline="\n") as file:
                file.write(markdown)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Wrote blank worksheets for 30 development labels, 30 regular responses and two oracles in {directory}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
