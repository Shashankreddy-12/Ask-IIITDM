"""Local cross-encoder ranking for already eligible evidence candidates."""

from dataclasses import dataclass
from importlib.metadata import version
from math import isfinite
from pathlib import Path
import platform
from time import perf_counter
from typing import Literal, Sequence

from pydantic import BaseModel, ConfigDict, Field

from scripts.documents import sha256
from scripts.preprocessing.models import Chunk

from apps.api.app.retrieval.embeddings import CACHE, validate_text
from apps.api.app.retrieval.service import Digest


class RerankError(RuntimeError):
    """The cross-encoder could not produce a complete valid ranking."""


class QueryTooLong(RerankError):
    """The query leaves no space for document tokens."""


class RerankerConfig(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    model: Literal["cross-encoder/ms-marco-MiniLM-L6-v2"]
    revision: str = Field(pattern=r"^[a-f0-9]{40}$")
    artifacts: dict[str, Digest]
    dependencies: dict[str, str]
    python: str
    device: Literal["cpu"] = "cpu"
    dtype: Literal["float32"] = "float32"
    batch_size: int = Field(default=8, ge=1, le=32)
    max_length: int = Field(default=512, ge=4, le=512)
    threads: int = Field(default=4, ge=1, le=32)


@dataclass(frozen=True)
class PairTokens:
    untruncated: int
    retained: int
    query_tokens: int
    retained_document_end: int


@dataclass(frozen=True)
class RankedCandidate:
    chunk: Chunk
    original_rank: int
    rank: int
    score: float
    tokens: PairTokens


@dataclass(frozen=True)
class Reranking:
    results: list[RankedCandidate]
    tokenization_ms: float
    inference_ms: float
    ordering_ms: float
    total_ms: float


class CrossEncoderReranker:
    def __init__(self, tokenizer, score_batch, config: RerankerConfig):
        if not tokenizer.is_fast or tokenizer.truncation_side != "right":
            raise ValueError("Reranking requires a fast tokenizer with right-side truncation.")
        self.tokenizer = tokenizer
        self.score_batch = score_batch
        self.config = config

    def encode_pairs(self, query, chunks, query_ids):
        texts = [chunk.embedding_text for chunk in chunks]
        queries = [query] * len(texts)
        raw = self.tokenizer(queries, texts, truncation=False, verbose=False)
        batch = self.tokenizer(
            queries, texts, max_length=self.config.max_length, truncation="only_second",
            padding=True, return_offsets_mapping=True,
        )
        offsets = batch.pop("offset_mapping")
        diagnostics = []
        for i, row in enumerate(batch["input_ids"]):
            sequences = batch.sequence_ids(i)
            original_doc = [token for token, side in zip(raw["input_ids"][i], raw.sequence_ids(i)) if side == 1]
            kept_doc = [token for token, side in zip(row, sequences) if side == 1]
            kept_query = [token for token, side in zip(row, sequences) if side == 0]
            original, retained = len(raw["input_ids"][i]), sum(batch["attention_mask"][i])
            if (kept_query != query_ids or kept_doc != original_doc[:len(kept_doc)]
                    or retained != min(original, self.config.max_length)):
                raise RerankError("Pair encoding did not preserve the complete query and expected document prefix.")
            end = max((offset[1] for offset, side in zip(offsets[i], sequences) if side == 1), default=0)
            diagnostics.append(PairTokens(original, retained, len(query_ids), end))
        return dict(batch), diagnostics

    def rerank(self, query: str, candidates: Sequence[Chunk]) -> Reranking:
        start = perf_counter()
        validate_text(query)
        unique = {}
        for rank, chunk in enumerate(candidates, 1):
            entry = unique.setdefault(chunk.chunk_id, (rank, chunk))
            if entry[1] is not chunk and entry[1].model_dump(include=set(Chunk.model_fields)) != (
                chunk.model_dump(include=set(Chunk.model_fields))
            ):
                raise RerankError("Duplicate candidate ID with conflicting source data.")
        if not unique:
            return Reranking([], 0.0, 0.0, 0.0, (perf_counter() - start) * 1000)

        query_start = perf_counter()
        query_ids = self.tokenizer(query, add_special_tokens=False, truncation=False, verbose=False)["input_ids"]
        if len(query_ids) + self.tokenizer.num_special_tokens_to_add(pair=True) >= self.config.max_length:
            raise QueryTooLong("The original query leaves no room for evidence within the pair token limit.")
        tokenization = perf_counter() - query_start
        inference = 0.0
        ordered = list(unique.values())
        scored = []
        for offset in range(0, len(ordered), self.config.batch_size):
            group = ordered[offset:offset + self.config.batch_size]
            batch_start = perf_counter()
            batch, diagnostics = self.encode_pairs(query, [chunk for _, chunk in group], query_ids)
            tokenization += perf_counter() - batch_start
            inference_start = perf_counter()
            try:
                scores = [float(score) for score in self.score_batch(batch)]
            except Exception as exc:
                raise RerankError(f"Cross-encoder inference failed ({type(exc).__name__}).") from exc
            inference += perf_counter() - inference_start
            if len(scores) != len(group) or not all(isfinite(score) for score in scores):
                raise RerankError("Expected one finite score per query-chunk pair.")
            scored.extend((score, rank, chunk, tokens)
                          for (rank, chunk), score, tokens in zip(group, scores, diagnostics))

        order_start = perf_counter()
        scored.sort(key=lambda row: (-row[0], row[2].chunk_id))
        results = [RankedCandidate(chunk, original, rank, score, tokens)
                   for rank, (score, original, chunk, tokens) in enumerate(scored, 1)]
        return Reranking(results, tokenization * 1000, inference * 1000, (perf_counter() - order_start) * 1000,
                         (perf_counter() - start) * 1000)


def load_cross_encoder(config: RerankerConfig, *, cache: Path = CACHE, download: bool = False):
    """Verify the checkpoint and load CPU FP32 logits without executing remote code."""
    from huggingface_hub import snapshot_download
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    start = perf_counter()
    packages = {name: version(name) for name in config.dependencies}
    if packages != config.dependencies or platform.python_version() != config.python:
        raise RerankError("The cross-encoder runtime differs from the pinned dependencies.")
    try:
        directory = Path(snapshot_download(
            config.model, revision=config.revision, cache_dir=cache, token=False,
            local_files_only=not download, allow_patterns=list(config.artifacts),
        ))
        if directory.name != config.revision or any(
            not (directory / file).is_file() or sha256(directory / file) != digest
            for file, digest in config.artifacts.items()
        ):
            raise RerankError("Cross-encoder checkpoint files differ from the pinned receipt.")
        tokenizer = AutoTokenizer.from_pretrained(
            directory, use_fast=True, local_files_only=True, trust_remote_code=False,
        )
        torch.set_num_threads(config.threads)
        model = AutoModelForSequenceClassification.from_pretrained(
            directory, dtype=torch.float32, use_safetensors=True, local_files_only=True, trust_remote_code=False,
        ).to("cpu").eval()
    except RerankError:
        raise
    except Exception as exc:
        raise RerankError(f"Local cross-encoder load failed ({type(exc).__name__}).") from exc
    if (model.config.num_labels != 1 or model.config.max_position_embeddings < config.max_length
            or any(p.device.type != "cpu" or p.dtype != torch.float32 for p in model.parameters())):
        raise RerankError("Expected a compatible single-logit CPU FP32 classifier.")

    def score(batch):
        with torch.inference_mode():
            logits = model(**{key: torch.tensor(value, device="cpu") for key, value in batch.items()}).logits
            if logits.shape != (len(batch["input_ids"]), 1):
                raise RerankError("Unexpected classifier output shape.")
            return logits[:, 0].tolist()

    runtime = {
        "model_load_ms": (perf_counter() - start) * 1000, "parameter_count": sum(p.numel() for p in model.parameters()),
        "device": next(model.parameters()).device.type, "dtype": str(next(model.parameters()).dtype),
        "torch_threads": torch.get_num_threads(), "python": platform.python_version(), "dependencies": packages,
    }
    return CrossEncoderReranker(tokenizer, score, config), runtime
