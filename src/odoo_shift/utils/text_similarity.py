"""Text similarity utilities using rapidfuzz.

Key design choices for Odoo naming:
- Model names use dots: 'hr.leave', 'account.move.line'
- Field names use underscores: 'partner_id', 'product_uom_qty'
- Acronyms must stay intact: 'hr' should NOT be split into 'h', 'r'
- Tokenization splits on dots and underscores for proper comparison
"""

from __future__ import annotations

import re

from rapidfuzz import fuzz
from rapidfuzz.distance import JaroWinkler


# Regex to split identifiers into meaningful tokens.
# Splits on: dots, underscores, and CamelCase boundaries.
# Keeps acronyms intact: "HTMLParser" -> ["HTML", "Parser"]
# Keeps "hr" intact: "hr.leave" -> ["hr", "leave"]
_TOKEN_SPLIT_RE = re.compile(
    r"[._]+"                     # split on dots and underscores
    r"|(?<=[a-z])(?=[A-Z])"      # camelCase boundary: aB -> a, B
    r"|(?<=[A-Z])(?=[A-Z][a-z])" # acronym boundary: ABc -> A, Bc (HTML|Parser)
)


def _tokenize(name: str) -> list[str]:
    """Split an Odoo name into lowercase tokens, preserving acronyms.

    Examples:
        'hr.leave' -> ['hr', 'leave']
        'account.move.line' -> ['account', 'move', 'line']
        'product_uom_qty' -> ['product', 'uom', 'qty']
        'HRLeave' -> ['hr', 'leave']
        'ir.actions.server' -> ['ir', 'actions', 'server']
    """
    # First split on dots and underscores
    parts = re.split(r"[._]+", name)
    tokens: list[str] = []
    for part in parts:
        if not part:
            continue
        # Then handle CamelCase within each part
        # Split on camelCase boundaries while preserving acronyms
        sub_tokens = re.sub(
            r"([A-Z]+)([A-Z][a-z])", r"\1_\2",  # HTMLParser -> HTML_Parser
            re.sub(r"([a-z\d])([A-Z])", r"\1_\2", part)  # camelCase -> camel_Case
        ).split("_")
        tokens.extend(t.lower() for t in sub_tokens if t)
    return tokens


def jaro_winkler_similarity(s1: str, s2: str) -> float:
    """Compute Jaro-Winkler similarity between two strings (0.0 to 1.0)."""
    if not s1 or not s2:
        return 0.0
    return JaroWinkler.similarity(s1, s2)


def token_sort_ratio(s1: str, s2: str) -> float:
    """Compute token sort ratio between two strings (0.0 to 1.0).

    Handles reordering of words (e.g. 'sale_order_line' vs 'order_line_sale').
    """
    if not s1 or not s2:
        return 0.0
    return fuzz.token_sort_ratio(s1, s2) / 100.0


def partial_ratio(s1: str, s2: str) -> float:
    """Compute partial match ratio (0.0 to 1.0).

    Good for detecting substrings (e.g. 'partner_id' in 'res_partner_id').
    """
    if not s1 or not s2:
        return 0.0
    return fuzz.partial_ratio(s1, s2) / 100.0


def combined_similarity(s1: str, s2: str) -> float:
    """Weighted combination of different similarity measures."""
    jw = jaro_winkler_similarity(s1, s2)
    ts = token_sort_ratio(s1, s2)
    return 0.6 * jw + 0.4 * ts


def model_name_similarity(name1: str, name2: str) -> float:
    """Compute similarity between two Odoo model or field names.

    Uses a combination of:
    1. Raw Jaro-Winkler on the full name (captures overall shape)
    2. Token-based Jaccard + ordered similarity (captures semantic overlap)

    This handles:
    - 'payment.acquirer' vs 'payment.provider' → high (shared prefix 'payment')
    - 'hr.leave' vs 'hr.time.off' → medium (shared 'hr')
    - 'account.common.journal.report' vs 'base.module.install.request' → low
    - Acronyms: 'hr' stays as one token, not split into 'h' + 'r'
    """
    if not name1 or not name2:
        return 0.0
    if name1 == name2:
        return 1.0

    # 1. Raw Jaro-Winkler on full string
    jw_raw = JaroWinkler.similarity(name1, name2)

    # 2. Token-based comparison
    tokens1 = _tokenize(name1)
    tokens2 = _tokenize(name2)

    if not tokens1 or not tokens2:
        return jw_raw

    set1 = set(tokens1)
    set2 = set(tokens2)

    # Jaccard coefficient on token sets
    intersection = set1 & set2
    union = set1 | set2
    jaccard = len(intersection) / len(union) if union else 0.0

    # Ordered token similarity: how many tokens match in sequence?
    # This rewards 'payment.acquirer' -> 'payment.provider' (same prefix order)
    ordered_matches = 0
    for i, t in enumerate(tokens1):
        if i < len(tokens2) and t == tokens2[i]:
            ordered_matches += 1
    ordered_score = ordered_matches / max(len(tokens1), len(tokens2))

    # Token Jaro-Winkler: compare the tokenized forms as space-joined strings
    token_str1 = " ".join(tokens1)
    token_str2 = " ".join(tokens2)
    jw_tokens = JaroWinkler.similarity(token_str1, token_str2)

    # Weighted combination:
    # - 30% raw JW (overall string shape)
    # - 25% token JW (handles reordering better)
    # - 25% Jaccard (pure semantic overlap)
    # - 20% ordered match (bonus for same-position tokens)
    return 0.30 * jw_raw + 0.25 * jw_tokens + 0.25 * jaccard + 0.20 * ordered_score


def xmlid_similarity(xmlid1: str, xmlid2: str) -> float:
    """Compute similarity between two XML IDs.

    Strips module prefix and compares the name parts.
    """
    name1 = xmlid1.split(".", 1)[-1] if "." in xmlid1 else xmlid1
    name2 = xmlid2.split(".", 1)[-1] if "." in xmlid2 else xmlid2
    return jaro_winkler_similarity(name1, name2)
