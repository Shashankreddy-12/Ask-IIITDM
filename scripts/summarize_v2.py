"""Recount the saved V2 reviews without running retrieval or calling Groq."""

import csv
from collections import Counter
from pathlib import Path

EVAL = Path(__file__).resolve().parents[1] / "eval"


def rows(path):
    with (EVAL / path).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file, delimiter="\t"))


def main():
    cases = rows("datasets/v2-final/cases.tsv")
    reviews = rows("reports/v2-final.tsv")
    keyed = {r["id"]: r for r in reviews}
    if len(keyed) != len(reviews) or len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Duplicate case ID")
    if set(keyed) != {c["id"] for c in cases}:
        raise ValueError("Review IDs differ from the frozen cases")
    for case in cases:
        if any(keyed[case["id"]][k] != v for k, v in case.items()):
            raise ValueError(f"Frozen case differs from review: {case['id']}")

    goals = Counter(r["goal"] for r in reviews)
    passed = Counter(r["goal"] for r in reviews
                     if r["outcome"] == ("Complete" if r["goal"] == "answer" else "Appropriate"))
    print(f"First attempts meeting criteria: {passed.total()}/{len(reviews)}")
    print(f"Complete answers: {passed['answer']}/{goals['answer']}")
    print(f"Appropriate boundary responses: {passed.total() - passed['answer']}/"
          f"{len(reviews) - goals['answer']}")
    for goal in ("partial", "clarify", "abstain"):
        print(f"  {goal}: {passed[goal]}/{goals[goal]}")
    supported = sum(int(r["supported"]) for r in reviews)
    claims = sum(int(r["claims"]) for r in reviews)
    print(f"Source-supported claims: {supported}/{claims}")
    print("Routes:", dict(Counter(r["route"] for r in reviews)))

    parts = rows("reports/v2-final-retrieval.tsv")
    before = sum(int(p["prior_hit"]) for p in parts)
    after = sum(int(p["final_hit"]) for p in parts)
    print(f"Separate offline reference-page hits at k=7: {before}/{len(parts)} -> {after}/{len(parts)}")


if __name__ == "__main__":
    main()
