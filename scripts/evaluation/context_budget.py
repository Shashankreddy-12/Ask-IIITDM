"""Offline estimator substitution for the sealed production context builder."""

from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from unittest.mock import patch

from apps.api.app.answering import context
from scripts.documents import sha256

TOKENIZER_VERSION = "0.12.0"
TOKENIZER_MODEL = "gpt-oss-20b"
TOKENIZER_NAME = "o200k_harmony"
VOCAB_CACHE_KEY = "fb374d419588a4632f3f557e76b4b70aebbca790"
VOCAB_SHA256 = "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"


def load_tokenizer(cache: Path):
    """Use the Phase 3 tokenizer and fail closed on a missing or mismatched local vocabulary."""
    try:
        if version("tiktoken") != TOKENIZER_VERSION:
            raise ValueError(f"Phase 6B.1 requires tiktoken=={TOKENIZER_VERSION}.")
    except PackageNotFoundError as exc:
        raise ValueError("Expose the existing Phase 3 tiktoken directory through PYTHONPATH.") from exc
    vocabulary = cache / VOCAB_CACHE_KEY
    if not vocabulary.is_file() or sha256(vocabulary) != VOCAB_SHA256:
        raise ValueError("The pinned Phase 3 vocabulary is missing or differs from its receipt.")

    import tiktoken

    # tiktoken reads the verified cache. Block its low-level file/network fallback.
    with patch.dict("os.environ", {"TIKTOKEN_CACHE_DIR": str(cache.resolve())}), patch(
        "tiktoken.load.read_file", side_effect=ValueError("Offline tokenizer cache miss.")
    ):
        encoding = tiktoken.encoding_for_model(TOKENIZER_MODEL)
    if encoding.name != TOKENIZER_NAME:
        raise ValueError("GPT-OSS tokenizer mapping differs from Phase 3.")
    return encoding


def model_input_estimate(messages, question, encoding):
    serialized = context._json({"messages": messages, "schema": context.RESPONSE_SCHEMA})
    question_reserve = (len(question.encode("utf-8")) + 1) // 2
    return len(encoding.encode_ordinary(serialized)) + question_reserve + context.FRAMING_RESERVE


@dataclass(frozen=True)
class AdmissionReplay:
    context: context.Context
    empty_input_units: int
    trials: list[dict]


def replay_context(request, retrieval, budget, completion, estimator):
    """Record real greedy trials in this synchronous offline process."""
    sizes = []

    def record(messages, question):
        size = estimator(messages, question)
        sizes.append(size)
        return size

    with patch.object(context, "estimate_input", record):
        result = context.build_context(request, retrieval, budget, completion)
    excluded = {item.rank: item.reason for item in result.excluded}
    trials = []
    trial_sizes = iter(sizes[1:])
    for item in retrieval.results:
        reason = excluded.get(item.rank)
        size = None if reason == "duplicate" else next(trial_sizes)
        trials.append({"rank": item.rank, "chunk_id": item.chunk_id, "admitted": reason is None,
                       "exclusion": reason, "trial_input_units": size,
                       "trial_with_completion": size + completion if size is not None else None})
    if next(trial_sizes, None) is not None:
        raise ValueError("The recorded trials differ from the production admission loop.")
    return AdmissionReplay(result, sizes[0], trials)
