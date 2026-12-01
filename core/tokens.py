"""Token estimation.

Claude Code does not expose a local tokenizer, so every figure produced here is
an ESTIMATE (about 4 characters per token for English/code, a little denser for
non-ASCII text). Real token counts come only from transcript `usage` fields and
are handled by the token-analytics module. The two are never mixed.
"""
from __future__ import annotations


def estimate(text: str | None) -> int:
    if not text:
        return 0
    n = len(text)
    non_ascii = sum(1 for ch in text[:4000] if ord(ch) > 127)
    ratio = 4.0 - 1.5 * (non_ascii / max(1, min(n, 4000)))
    return max(1, int(n / ratio + 0.5))


def pct(saved: float, total: float) -> float:
    return round(100.0 * saved / total, 1) if total else 0.0
