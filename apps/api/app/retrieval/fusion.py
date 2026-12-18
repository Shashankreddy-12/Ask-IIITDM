"""Unweighted reciprocal rank fusion over stable chunk identities."""

from dataclasses import dataclass
from fractions import Fraction

from pydantic import BaseModel, ConfigDict, Field


class HybridConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    dense_pool: int = Field(default=20, ge=1, le=50)
    lexical_pool: int = Field(default=20, ge=1, le=50)
    rrf_constant: int = Field(default=60, ge=1)


@dataclass(frozen=True)
class ArmRank:
    row: dict
    rank: int


@dataclass(frozen=True)
class FusedCandidate:
    row: dict
    dense: ArmRank | None
    lexical: ArmRank | None
    dense_contribution: Fraction
    lexical_contribution: Fraction

    @property
    def score(self) -> Fraction:
        return self.dense_contribution + self.lexical_contribution


def unique_ranks(rows: list[dict]) -> dict[str, ArmRank]:
    ranked = {}
    for rank, row in enumerate(rows, 1):
        ranked.setdefault(row["chunk_id"], ArmRank(row, rank))
    return ranked


def fuse(dense: dict[str, ArmRank], lexical: dict[str, ArmRank], config: HybridConfig) -> list[FusedCandidate]:
    scores = []
    for chunk_id in dense.keys() | lexical.keys():
        d, l = dense.get(chunk_id), lexical.get(chunk_id)
        scores.append(FusedCandidate(
            (d or l).row, d, l,
            Fraction(1, config.rrf_constant + d.rank) if d else Fraction(0),
            Fraction(1, config.rrf_constant + l.rank) if l else Fraction(0),
        ))
    # Exact fractions keep mathematical ties independent of rounding.
    return sorted(scores, key=lambda hit: (-hit.score, hit.row["chunk_id"]))
