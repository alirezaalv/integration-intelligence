"""Cheap token estimate used for context budgeting when no tokenizer is available."""


def estimate_tokens(text: str) -> int:
    # ~4 characters per token is a standard rough estimate for English/code.
    return max(1, len(text) // 4)
