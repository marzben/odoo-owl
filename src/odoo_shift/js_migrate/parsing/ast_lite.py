"""Lightweight AST extraction via brace-matching.

Handles nested braces, string literals, and comments to extract
method bodies and object blocks from JavaScript source code.
"""

from __future__ import annotations


def extract_block(source: str, start_pos: int) -> str:
    """Extract a brace-delimited block starting at the given position.

    The start_pos should point to the opening brace '{'.
    Returns the content between the braces (exclusive).
    """
    if start_pos >= len(source) or source[start_pos] != "{":
        return ""

    depth = 0
    i = start_pos
    length = len(source)

    while i < length:
        ch = source[i]

        # Skip string literals
        if ch in ('"', "'", "`"):
            i = _skip_string(source, i, ch)
            continue

        # Skip single-line comments
        if ch == "/" and i + 1 < length:
            if source[i + 1] == "/":
                i = _skip_line_comment(source, i)
                continue
            elif source[i + 1] == "*":
                i = _skip_block_comment(source, i)
                continue

        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start_pos + 1 : i]

        i += 1

    # Unmatched braces — return what we have
    return source[start_pos + 1 :]


def find_method_body(source: str, method_name: str) -> str:
    """Find and extract the body of a method defined as `name: function(...) {`.

    Returns the body content or empty string if not found.
    """
    import re

    pattern = re.compile(
        rf"""{re.escape(method_name)}\s*:\s*function\s*\([^)]*\)\s*\{{""",
        re.DOTALL,
    )
    match = pattern.search(source)
    if not match:
        return ""

    # Find the opening brace position
    brace_pos = match.end() - 1
    return extract_block(source, brace_pos)


def find_object_block(source: str, start_pos: int) -> str:
    """Extract an object literal starting at the given position.

    Scans forward from start_pos to find the first '{' and extracts
    the full block.
    """
    i = start_pos
    length = len(source)
    while i < length:
        if source[i] == "{":
            return extract_block(source, i)
        i += 1
    return ""


def _skip_string(source: str, pos: int, quote: str) -> int:
    """Skip a string literal (single, double, or template)."""
    i = pos + 1
    length = len(source)

    if quote == "`":
        # Template literal — handle ${} interpolation
        while i < length:
            ch = source[i]
            if ch == "\\":
                i += 2
                continue
            if ch == "`":
                return i + 1
            if ch == "$" and i + 1 < length and source[i + 1] == "{":
                # Skip interpolation block
                i += 2
                depth = 1
                while i < length and depth > 0:
                    if source[i] == "{":
                        depth += 1
                    elif source[i] == "}":
                        depth -= 1
                    elif source[i] == "\\":
                        i += 1
                    i += 1
                continue
            i += 1
        return i

    # Regular string
    while i < length:
        ch = source[i]
        if ch == "\\":
            i += 2
            continue
        if ch == quote:
            return i + 1
        i += 1
    return i


def _skip_line_comment(source: str, pos: int) -> int:
    """Skip a // comment to end of line."""
    i = pos + 2
    length = len(source)
    while i < length and source[i] != "\n":
        i += 1
    return i + 1 if i < length else i


def _skip_block_comment(source: str, pos: int) -> int:
    """Skip a /* ... */ block comment."""
    i = pos + 2
    length = len(source)
    while i < length - 1:
        if source[i] == "*" and source[i + 1] == "/":
            return i + 2
        i += 1
    return length
