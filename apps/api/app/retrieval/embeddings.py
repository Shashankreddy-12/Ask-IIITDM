"""Pinned BGE inference with validation of the actual untruncated model input."""

from collections.abc import Sequence
from functools import cached_property
from importlib.metadata import version
import os
from pathlib import Path
import platform
from threading import Lock

import numpy as np

from scripts.documents import ROOT, sha256
from scripts.preprocessing.tokenization import DIGEST, REVISION, tokenizer

from .corpus import identity

MODEL = "BAAI/bge-small-en-v1.5"
CACHE = ROOT / "data/processed/model-cache"
WEIGHTS_SHA256 = "3c9f31665447c8911517620762200d2245a2518d6e7208acc78cd9db317e21ad"
MODEL_ARTIFACTS = {
    "model.safetensors": WEIGHTS_SHA256,
    "modules.json": "84e40c8e006c9b1d6c122e02cba9b02458120b5fb0c87b746c41e0207cf642cf",
    "config.json": "094f8e891b932f2000c92cfc663bac4c62069f5d8af5b5278c4306aef3084750",
    "config_sentence_transformers.json": "940d5f50db195fa6e5e6a4f122c095f77880de259d74b14a65779ed48bdd7c56",
    "sentence_bert_config.json": "84e39fda68ccbff05bfa723ae9c0e70e23e2ec373b76e0f8c6e71af72a693cbf",
    "tokenizer.json": DIGEST,
    "tokenizer_config.json": "9261e7d79b44c8195c1cada2b453e55b00aeb81e907a6664974b4d7776172ab3",
    "special_tokens_map.json": "b6d346be366a7d1d48332dbc9fdf3bf8960b5d879522b7799ddba59e76237ee3",
    "vocab.txt": "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3",
    "1_Pooling/config.json": "d1caf60c96f5fba2157c0c26b76d80818fad6cf0b8eb5e73ec372ff9818eba5c",
}
DIMENSION = 384
MAX_TOKENS = 512
NORM_TOLERANCE = 1e-4
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "
CONFIGURATION = {
    "format": 1,
    "model": MODEL,
    "revision": REVISION,
    "weights_sha256": WEIGHTS_SHA256,
    "tokenizer_sha256": DIGEST,
    "dimension": DIMENSION,
    "max_tokens_including_special_tokens": MAX_TOKENS,
    "pooling": "checkpoint_cls",
    "normalization": "checkpoint_l2",
    "compute_dtype": "float32",
    "embedding_dtype": "float32",
    "truncation": "reject",
    "document_input": "verbatim",
    "query_input": "strip_outer_whitespace_and_replace_leading_instruction",
    "query_instruction": QUERY_INSTRUCTION,
}


class InvalidText(ValueError):
    """Text cannot be represented under the current model contract."""


class ModelUnavailable(RuntimeError):
    """The local checkpoint or its runtime cannot initialize."""


class InferenceError(RuntimeError):
    """Model execution, tokenizer compatibility, or output validation failed."""


def validate_text(value: str) -> None:
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise InvalidText("Text must be a nonempty Unicode string without NUL characters.")
    try:
        value.encode("utf-8")
    except UnicodeError as exc:
        raise InvalidText("Text contains invalid Unicode.") from exc


def format_query(query: str) -> str:
    validate_text(query)
    query = query.strip()
    while query.startswith(QUERY_INSTRUCTION):
        query = query[len(QUERY_INSTRUCTION):].lstrip()
    if query == QUERY_INSTRUCTION.rstrip():
        query = ""
    validate_text(query)
    return QUERY_INSTRUCTION + query


def validate_vectors(vectors: np.ndarray, count: int) -> np.ndarray:
    if vectors.shape != (count, DIMENSION) or vectors.dtype != np.float32:
        raise InferenceError(f"Expected {count} float32 vectors of dimension {DIMENSION}.")
    if not np.isfinite(vectors).all():
        raise InferenceError("Embedding contains non-finite values.")
    norms = np.linalg.norm(vectors.astype(np.float64), axis=1)
    if not np.all(np.abs(norms - 1) <= NORM_TOLERANCE):
        raise InferenceError("Embedding norms are outside the allowed unit-norm tolerance.")
    return vectors


def resolve_checkpoint(*, download: bool = False) -> Path:
    from huggingface_hub import snapshot_download

    path = Path(snapshot_download(
        MODEL, revision=REVISION, cache_dir=CACHE, token=False, allow_patterns=list(MODEL_ARTIFACTS),
        local_files_only=not download,
    ))
    if path.name != REVISION:
        raise ModelUnavailable("Cached model revision disagrees with the pin.")
    for name, digest in MODEL_ARTIFACTS.items():
        if not (path / name).is_file() or sha256(path / name) != digest:
            raise ModelUnavailable(f"Pinned model file is missing or has changed: {name}.")
    return path


class EmbeddingService:
    def __init__(self, batch_size: int = 32, cpu_threads: int | None = None):
        if type(batch_size) is not int or not 1 <= batch_size <= 128:
            raise ValueError("Batch size must be from 1 to 128.")
        self.batch_size = batch_size
        self.cpu_threads = min(4, os.cpu_count() or 1) if cpu_threads is None else cpu_threads
        if type(self.cpu_threads) is not int or not 1 <= self.cpu_threads <= 32:
            raise ValueError("CPU threads must be from 1 to 32.")
        self._model = None
        self._initialization = Lock()
        self._inference = Lock()

    @property
    def configuration(self) -> dict:
        return CONFIGURATION.copy()

    @property
    def configuration_id(self) -> str:
        return identity(self.configuration)

    @cached_property
    def runtime(self) -> dict:
        packages = ("sentence-transformers", "torch", "transformers", "numpy", "tokenizers",
                    "huggingface-hub", "safetensors", "pgvector", "psycopg")
        return {
            "device": "cpu", "batch_size": self.batch_size, "cpu_threads": self.cpu_threads,
            "python": platform.python_version(), "packages": {name: version(name) for name in packages},
        }

    def load_model(self):
        with self._initialization:
            if self._model is None:
                self._model = self._load_model()
            return self._model

    def _load_model(self):
        try:
            import torch
            from sentence_transformers import SentenceTransformer
            from sentence_transformers.sentence_transformer.modules import Normalize, Pooling

            checkpoint = resolve_checkpoint()
            torch.set_num_threads(self.cpu_threads)
            model = SentenceTransformer(
                str(checkpoint), device="cpu", local_files_only=True, trust_remote_code=False,
                model_kwargs={"use_safetensors": True, "dtype": torch.float32},
            ).float().eval()
            if (len(model) != 3 or not isinstance(model[1], Pooling) or model[1].pooling_mode != "cls"
                    or not isinstance(model[2], Normalize)
                    or model.get_embedding_dimension() != DIMENSION
                    or model.max_seq_length != MAX_TOKENS or not model.tokenizer.is_fast
                    or any(p.dtype != torch.float32 for p in model.parameters())):
                raise ModelUnavailable("Checkpoint does not meet the BGE inference contract.")
            return model
        except ModelUnavailable:
            raise
        except Exception as exc:
            raise ModelUnavailable(f"Could not load pinned BGE checkpoint ({type(exc).__name__}). "
                                   "Run the explicit model setup command.") from exc

    def _prepare(self, model, texts: Sequence[str], recorded_counts: Sequence[int] | None):
        try:
            features = model.preprocess(
                list(texts), processing_kwargs={"text": {"truncation": False, "add_special_tokens": True}},
            )
            ids = features["input_ids"][features["attention_mask"].bool()].tolist()
            lengths = features["attention_mask"].sum(dim=1).tolist()
        except Exception as exc:
            raise InferenceError(f"Model tokenization failed ({type(exc).__name__}).") from exc
        self.validate_tokens(texts, ids, lengths, recorded_counts)
        return features

    @staticmethod
    def validate_tokens(texts: Sequence[str], ids: list[int], lengths: list[int],
                        recorded_counts: Sequence[int] | None) -> None:
        if len(lengths) != len(texts) or sum(lengths) != len(ids):
            raise InferenceError("Model tokenizer returned invalid token counts.")
        offset = 0
        for index, (text, length) in enumerate(zip(texts, lengths, strict=True)):
            if length > MAX_TOKENS:
                raise InvalidText(f"Input {index + 1} exceeds the {MAX_TOKENS}-token model limit.")
            frozen = tokenizer().encode(text, add_special_tokens=True).ids
            if (frozen != ids[offset:offset + length]
                    or (recorded_counts is not None and recorded_counts[index] != length)):
                raise InferenceError(f"Runtime and frozen tokenizer disagree at batch input {index + 1}.")
            offset += length

    def _process(self, texts: Sequence[str], recorded_counts: Sequence[int] | None, *, encode: bool):
        if not isinstance(texts, Sequence) or isinstance(texts, str) or not texts:
            raise InvalidText("Supply a nonempty sequence of texts.")
        if recorded_counts is not None and len(recorded_counts) != len(texts):
            raise InvalidText("Recorded counts must align with the document batch.")
        for text in texts:
            validate_text(text)
        model = self.load_model()
        output = []
        with self._inference:
            for start in range(0, len(texts), self.batch_size):
                batch = texts[start:start + self.batch_size]
                counts = None if recorded_counts is None else recorded_counts[start:start + self.batch_size]
                features = self._prepare(model, batch, counts)
                if encode:
                    output.append(self._encode(model, features, len(batch)))
        return np.concatenate(output) if encode else None

    @staticmethod
    def _encode(model, features, count: int) -> np.ndarray:
        import torch

        try:
            with torch.inference_mode():
                output = model(features)["sentence_embedding"].cpu().numpy()
        except Exception as exc:
            raise InferenceError(f"BGE inference failed ({type(exc).__name__}).") from exc
        return validate_vectors(output, count)

    def verify_document_tokens(self, texts: Sequence[str], recorded_counts: Sequence[int]) -> None:
        self._process(texts, recorded_counts, encode=False)

    def embed_documents(self, texts: Sequence[str], recorded_counts: Sequence[int] | None = None) -> np.ndarray:
        return self._process(texts, recorded_counts, encode=True)

    def embed_query(self, query: str) -> np.ndarray:
        formatted = format_query(query)
        if len(tokenizer().encode(formatted, add_special_tokens=True).ids) > MAX_TOKENS:
            raise InvalidText(f"Query exceeds the {MAX_TOKENS}-token model limit including the instruction.")
        return self._process([formatted], None, encode=True)[0]
