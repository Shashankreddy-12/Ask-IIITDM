from functools import lru_cache
from pathlib import Path

from tokenizers import Tokenizer
from scripts.documents import sha256

REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
DIGEST = "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"


@lru_cache(maxsize=1)
def tokenizer() -> Tokenizer:
    path = Path(__file__).parent / "assets/tokenizer.json"
    if sha256(path) != DIGEST:
        raise ValueError("Tokenizer checksum mismatch")
    tok = Tokenizer.from_file(str(path))
    tok.no_truncation()
    tok.no_padding()
    return tok


def count(text: str) -> int:
    return len(tokenizer().encode(text, add_special_tokens=True).ids)


def offsets(text: str) -> list[tuple[int, int]]:
    return tokenizer().encode(text, add_special_tokens=False).offsets
