"""Index the 32 receipt-bound Phase 4 records for independent human review."""

from argparse import ArgumentParser
from pathlib import Path

from scripts.audit_reliable_answer import PACKET, PACKET_SHA256
from scripts.evaluate import LOCAL_OUTPUT, output_path
from scripts.evaluate_reranking import verified_trace
from scripts.evaluation.dataset import read_development

WORKSHEET = LOCAL_OUTPUT / "phase7c2-human-review.md"


def cell(value):
    return " ".join(value.split()).replace("|", r"\|")


def render_worksheet(packet, development_ids):
    identity = packet["identity"]
    records = packet["records"]
    regular = [row for row in records.values() if row["cohort"] == "regular_development"]
    oracle = [row for row in records.values() if row["cohort"] == "oracle"]
    if (identity["split"] != "development" or len(records) != 32 or len(regular) != 30 or len(oracle) != 2
            or {row["case"]["case_id"] for row in regular} != development_ids
            or any(row["case"]["case_id"] not in development_ids for row in oracle)
            or set(records) != {row["review_id"] for row in records.values()}
            or any(row["review_status"] != "not_submitted" for row in records.values())):
        raise ValueError("Worksheet requires the unjudged Phase 4 development and oracle records.")
    blocks = [
        "# Ask-IIITDM independent Phase 4 review worksheet",
        "",
        f"Archive SHA-256: {identity['run_sha256']}",
        f"Packet SHA-256: {PACKET_SHA256}",
        "",
        "Open the [review packet](phase7a-semantic-baseline/review-packet.json) at the exact record ID below. "
        "Its archived response, admitted evidence and exact cited passages are the review material. "
        "Copy the [original blank template](phase7a-semantic-baseline/semantic-judgments.template.json) "
        "for formal submission and preserve the run, dataset and configuration bindings.",
        "",
        "1. Verify the provisional source label against document identity, programme, version, term, cohort "
        "and physical page. Record unsupported labels or inadequate source evidence for separate label review.",
        "2. Mark which required fact IDs the answer covers. Check each part of multipart questions and any "
        "conditions, exceptions or qualifications across sources.",
        "3. Confirm or revise the draft claim list. For each material claim, check support in admitted evidence "
        "and separately judge whether each cited passage supports that claim. Citation identity alone is insufficient.",
        "4. Review abstentions, clarification requests and conflicts against the admitted evidence and requested scope. "
        "Record unavailable judgments as unjudged. Technical failures belong in their own denominator.",
        "5. Keep the regular and oracle records separate. An oracle uses supplied evidence. Use independent judgments "
        "and leave the original archived records and provisional labels intact.",
        "",
        "The archived status column is technical metadata. All judgment columns are blank.",
        "",
    ]
    for title, rows in (("Regular development (30)", regular), ("Oracle controls (2)", oracle)):
        blocks.extend([f"## {title}", "",
                       "| Record | Question | Archived status | Required fact IDs | Label / source review | Correctness / facts addressed | Claim support | Citations | Abstention / notes |",
                       "|---|---|---|---|---|---|---|---|---|"])
        for row in rows:
            case = row["case"]
            status = row["response_status"] or ("technical failure" if row["technical_failure"] else "unavailable")
            facts = ", ".join(fact["id"] for fact in case["required_facts"]) or "None specified"
            blocks.append(f"| {row['review_id']} | {cell(case['question'])} | {status} | {cell(facts)} | | | | | |")
        blocks.append("")
    return "\n".join(blocks)


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=WORKSHEET)
    args = parser.parse_args(argv)
    try:
        output = output_path(args.output)
        if output.parent != LOCAL_OUTPUT:
            raise ValueError("Place the worksheet next to the packet directory to keep its links valid.")
        packet = verified_trace(PACKET, PACKET_SHA256)
        manifest, labels = read_development()
        if packet["dataset_manifest"] != manifest.model_dump(mode="json"):
            raise ValueError("Worksheet packet and development dataset identities differ.")
        markdown = render_worksheet(packet, {label.id for label in labels})
        with output.open("xb") as stream:
            stream.write(markdown.encode("utf-8"))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Indexed 30 regular and two oracle records in {output}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
