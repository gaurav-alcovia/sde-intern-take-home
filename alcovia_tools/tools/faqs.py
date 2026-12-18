from __future__ import annotations

import re
from typing import Any

from ..auth import Caller
from ..errors import ErrorCode, ToolError
from ..repository import DataStore
from ..schemas import require_non_empty_str, validate_args

_SEARCH_ALLOWED = frozenset({"query"})
_MAX_RESULTS = 5

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "is",
        "are",
        "am",
        "was",
        "were",
        "do",
        "does",
        "did",
        "i",
        "my",
        "me",
        "we",
        "our",
        "you",
        "your",
        "they",
        "their",
        "he",
        "she",
        "can",
        "could",
        "would",
        "should",
        "how",
        "what",
        "when",
        "where",
        "who",
        "why",
        "which",
        "to",
        "of",
        "for",
        "on",
        "in",
        "at",
        "by",
        "from",
        "and",
        "or",
        "if",
        "it",
        "its",
        "this",
        "that",
        "these",
        "those",
        "be",
        "been",
        "will",
        "with",
        "about",
        "there",
        "get",
        "have",
        "has",
        "had",
        "any",
    }
)


def _stem_token(word: str) -> str:
    """Apply lightweight, conservative suffix normalization for FAQ matching."""
    if len(word) <= 4:
        return word
    for suffix in ("ing", "ied", "ies", "es", "ed", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            if suffix == "ies":
                return f"{word[:-3]}y"
            if suffix == "ied":
                return f"{word[:-3]}y"
            return word[: -len(suffix)]
    return word


def _extract_terms(text: str) -> tuple[set[str], set[str]]:
    """Return (exact_tokens, stemmed_tokens) excluding stopwords and single chars."""
    exact: set[str] = set()
    stemmed: set[str] = set()
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if word in _STOPWORDS or len(word) < 2:
            continue
        exact.add(word)
        stemmed.add(_stem_token(word))
    return exact, stemmed


def search_faqs(caller: Caller, args: dict[str, Any], store: DataStore) -> dict[str, Any]:
    """Search programme FAQs, enforcing audience visibility and recency ranking."""
    validate_args(args, allowed=_SEARCH_ALLOWED, required=_SEARCH_ALLOWED)
    query = require_non_empty_str(
        args,
        "query",
        empty_error=ErrorCode.NEEDS_CLARIFICATION,
        empty_message="Query is empty; ask a specific question about the programme.",
        max_length=500,
    )

    q_exact, q_stemmed = _extract_terms(query)
    if not q_exact:
        raise ToolError(
            ErrorCode.NEEDS_CLARIFICATION,
            "Query is too vague; include specific keywords about what you want to know.",
        )

    visible_faqs = [
        faq
        for faq in store.faqs
        if caller.role == "coach" or faq.get("audience", "all") != "internal"
    ]

    ranked: list[tuple[int, str, dict[str, Any]]] = []
    for faq in visible_faqs:
        fq_exact, fq_stemmed = _extract_terms(faq["question"])
        fa_exact, fa_stemmed = _extract_terms(faq["answer"])

        # Exact matches score higher than stem-only matches; question matches outweigh answers.
        score = (
            4 * len(q_exact & fq_exact)
            + 2 * len((q_stemmed & fq_stemmed) - (q_exact & fq_exact))
            + 2 * len(q_exact & fa_exact)
            + 1 * len((q_stemmed & fa_stemmed) - (q_exact & fa_exact))
        )
        if score > 0:
            ranked.append((score, str(faq["updated_at"]), faq))

    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)

    return {
        "results": [
            {
                "faq_id": faq["faq_id"],
                "question": faq["question"],
                "answer": faq["answer"],
                "updated_at": faq["updated_at"],
            }
            for _, _, faq in ranked[:_MAX_RESULTS]
        ]
    }
