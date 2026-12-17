"""Validate saved runs and bind review or comparison inputs to their identities."""

from hashlib import sha256
import json
from pathlib import Path

from scripts.documents import ROOT
from .dataset import select_cases
from .review import review_key
from .run import configuration_kind, load_config

RECEIPT = ROOT / "eval/reports/phase4-reference.json"


def reference_receipt() -> dict:
    return json.loads(RECEIPT.read_bytes())


def is_reference_cohort(manifest, split: str, regular_ids: set, complete_split_ids: set) -> bool:
    receipt = reference_receipt()
    return (split == "development" and regular_ids == complete_split_ids
            and (manifest.version, manifest.development_sha256, manifest.holdout_sha256) ==
            (receipt["dataset_version"], receipt["development_sha256"], receipt["holdout_sha256"]))


def load_saved_run(path: Path, config_path: Path, manifest, cases, *, final_holdout: bool = False):
    raw = path.read_bytes()
    run = json.loads(raw)
    if run["schema_version"] != 1 or run["dataset"] != manifest.model_dump():
        raise ValueError("Saved run requires the exact dataset version and split hashes.")
    split = run["split"]
    if split not in {"development", "holdout"} or run["mode"] not in {"offline", "hosted"}:
        raise ValueError("Unknown saved run split or mode.")
    selected = {case.id: case for case in select_cases(cases, split, final_holdout=final_holdout)}
    config, config_digest = load_config(config_path)
    if (run["config"], run["config_sha256"], config.snapshot_id) != (
        config.model_dump(mode="json"), config_digest, manifest.snapshot_id,
    ):
        raise ValueError("Saved run does not match the supplied configuration and corpus snapshot.")
    rows = {}
    for row in [*run["rows"], *(item | {"pending": True} for item in run["remaining"])]:
        case = selected.get(row["id"])
        key = review_key(row)
        if (case is None or key in rows or type(row["oracle"]) is not bool
                or row["oracle"] and (split != "development" or row["id"] not in config.oracle_cases)
                or not row.get("pending") and (row["category"], row["answerability"]) !=
                (case.category, case.answerability)):
            raise ValueError("Saved run contains duplicate or invalid case records.")
        answer = row.get("answer")
        if answer and (
            answer["snapshot_id"], answer["embedding_configuration_id"], answer["strategy"],
            answer["prompt_version"], answer["model"], answer["provider"],
            answer["context_budget_tokens"], answer["generation_settings"],
        ) != (
            config.snapshot_id, config.embedding_configuration_id, config.strategy,
            config.prompt_sha256, config.model, config.provider,
            config.context_budget, config.generation_settings.model_dump(),
        ):
            raise ValueError("Saved response does not match the run's production identity.")
        rows[key] = row
    regular_ids = {key for key, row in rows.items() if not row["oracle"]}
    if not regular_ids or any(row["id"] not in regular_ids for row in rows.values()):
        raise ValueError("Saved run has an empty cohort or an unpaired oracle.")
    digest = sha256(raw).hexdigest()
    receipt = reference_receipt()
    original_name = {
        "phase4-v1-development-hosted.json": "hosted_sha256",
        "phase4-v1-development-offline.json": "offline_sha256",
    }.get(path.name)
    if original_name and digest != receipt[original_name]:
        raise ValueError("Original Phase 4 trace does not match the pinned receipt.")
    kind = configuration_kind(config, config_digest)
    reference_cohort = is_reference_cohort(manifest, split, regular_ids, set(selected))
    if (kind == "phase3_baseline_configuration" and reference_cohort
            and digest == receipt[f"{run['mode']}_sha256"]):
        provenance = "original_phase4_reference"
    elif run.get("verified_production_commit") == config.production_commit:
        provenance = "source_verified_capture"
    else:
        provenance = "source_verification_unrecorded"
    identity = {
        "run_sha256": digest, "dataset_version": manifest.version,
        "dataset_sha256": getattr(manifest, f"{split}_sha256"), "configuration_sha256": config_digest,
        "split": split,
    }
    return run, rows, selected, identity | {
        "configuration_kind": kind, "capture_provenance": provenance,
        "reference_cohort": reference_cohort,
    }


def judgment_binding(identity: dict) -> dict:
    return {key: identity[key] for key in
            ("run_sha256", "dataset_version", "dataset_sha256", "configuration_sha256", "split")}
