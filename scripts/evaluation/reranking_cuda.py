"""Pinned CUDA FP32 execution for the offline cross-encoder comparison."""

import gc
from importlib.metadata import version
from pathlib import Path
import platform
from time import perf_counter
from typing import Literal

from pydantic import Field

from apps.api.app.retrieval.embeddings import CACHE
from scripts.documents import sha256
from scripts.evaluation.reranking import CrossEncoderReranker, RerankError, RerankerConfig


class CudaRerankerConfig(RerankerConfig):
    model: Literal["BAAI/bge-reranker-base", "cross-encoder/ms-marco-MiniLM-L6-v2"]
    device: Literal["cuda"] = "cuda"
    allow_tf32: Literal[False] = False
    max_length: Literal[512] = 512
    batch_size: int = Field(default=4, ge=1, le=4)


def load_cuda_reranker(config: CudaRerankerConfig, *, cache: Path = CACHE):
    """Verify local checkpoint receipts and load a single-logit FP32 classifier."""
    from huggingface_hub import snapshot_download
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    start = perf_counter()
    if not torch.cuda.is_available():
        raise RerankError(f"CUDA unavailable in PyTorch {torch.__version__} (runtime {torch.version.cuda}).")
    packages = {name: version(name) for name in config.dependencies}
    if (packages != config.dependencies or torch.__version__ != config.dependencies.get("torch")
            or platform.python_version() != config.python):
        raise RerankError("The CUDA runtime differs from the pinned dependencies.")
    device = torch.device("cuda:0")
    available, total = torch.cuda.mem_get_info(device)
    torch.cuda.reset_peak_memory_stats(device)
    torch.set_num_threads(config.threads)
    torch.set_float32_matmul_precision("highest")
    torch.backends.cuda.matmul.allow_tf32 = config.allow_tf32
    torch.backends.cudnn.allow_tf32 = config.allow_tf32
    try:
        verify_started = perf_counter()
        directory = Path(snapshot_download(
            config.model, revision=config.revision, cache_dir=cache, token=False,
            local_files_only=True, allow_patterns=list(config.artifacts),
        ))
        if directory.name != config.revision or any(
            not (directory / name).is_file() or sha256(directory / name) != digest
            for name, digest in config.artifacts.items()
        ):
            raise RerankError("Cross-encoder checkpoint files differ from the pinned receipt.")
        verified = perf_counter()
        tokenizer = AutoTokenizer.from_pretrained(
            directory, use_fast=True, local_files_only=True, trust_remote_code=False,
        )
        tokenizer_loaded = perf_counter()
        model = AutoModelForSequenceClassification.from_pretrained(
            directory, dtype=torch.float32, use_safetensors=True, local_files_only=True,
            trust_remote_code=False,
        ).to(device).eval()
        torch.cuda.synchronize(device)
        model_loaded = perf_counter()
    except RerankError:
        raise
    except Exception as exc:
        raise RerankError(f"Local CUDA cross-encoder load failed ({type(exc).__name__}).") from exc
    if (model.config.num_labels != 1 or model.config.max_position_embeddings < config.max_length
            or any(p.device != device or p.dtype != torch.float32 for p in model.parameters())):
        raise RerankError("Expected a compatible single-logit CUDA FP32 classifier.")

    def score(batch):
        with torch.inference_mode(), torch.autocast(device_type="cuda", enabled=False):
            logits = model(**{key: torch.tensor(values, device=device) for key, values in batch.items()}).logits
            if logits.shape != (len(batch["input_ids"]), 1) or logits.dtype != torch.float32:
                raise RerankError("Unexpected classifier output shape or precision.")
            return logits[:, 0].cpu().tolist()

    runtime = {
        "model_load_ms": (perf_counter() - start) * 1000,
        "artifact_verification_ms": (verified - verify_started) * 1000,
        "tokenizer_load_ms": (tokenizer_loaded - verified) * 1000,
        "model_initialization_ms": (model_loaded - tokenizer_loaded) * 1000,
        "parameter_count": sum(p.numel() for p in model.parameters()),
        "device": str(device), "device_name": torch.cuda.get_device_name(device),
        "capability": torch.cuda.get_device_capability(device), "dtype": str(next(model.parameters()).dtype),
        "cuda_runtime": torch.version.cuda, "cudnn_version": torch.backends.cudnn.version(),
        "matmul_allow_tf32": torch.backends.cuda.matmul.allow_tf32,
        "cudnn_allow_tf32": torch.backends.cudnn.allow_tf32,
        "float32_matmul_precision": torch.get_float32_matmul_precision(),
        "free_cuda_bytes_at_load": available, "total_cuda_bytes": total,
        "model_peak_allocated_bytes": torch.cuda.max_memory_allocated(device),
        "torch_threads": torch.get_num_threads(), "python": platform.python_version(),
        "dependencies": packages, "platform": platform.platform(),
    }
    return CrossEncoderReranker(tokenizer, score, config), runtime


def rerank_with_batch_backoff(reranker, query, candidates, case_id, changes):
    """Retry the full query at smaller batches only after a CUDA allocation failure."""
    import torch

    while True:
        started = perf_counter()
        batch_size = reranker.config.batch_size
        try:
            return reranker.rerank(query, candidates)
        except RerankError as exc:
            if not isinstance(exc.__cause__, torch.cuda.OutOfMemoryError) or batch_size == 1:
                raise
            changes.append({"case_id": case_id, "from": batch_size, "to": batch_size // 2,
                            "failed_attempt_ms": (perf_counter() - started) * 1000})
        gc.collect()
        torch.cuda.empty_cache()
        reranker.config = type(reranker.config).model_validate(
            reranker.config.model_dump() | {"batch_size": batch_size // 2}
        )
