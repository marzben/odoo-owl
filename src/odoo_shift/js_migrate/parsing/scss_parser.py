"""SCSS parser for detecting Bootstrap 4 class usage."""

from __future__ import annotations

import re

from ..models import ScssFileInfo

# Bootstrap 4 classes that need migration to BS5
BS4_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ml-", re.compile(r"\bml-(\d+)\b")),
    ("mr-", re.compile(r"\bmr-(\d+)\b")),
    ("pl-", re.compile(r"\bpl-(\d+)\b")),
    ("pr-", re.compile(r"\bpr-(\d+)\b")),
    ("float-left", re.compile(r"\bfloat-left\b")),
    ("float-right", re.compile(r"\bfloat-right\b")),
    ("text-left", re.compile(r"\btext-left\b")),
    ("text-right", re.compile(r"\btext-right\b")),
    ("font-weight-bold", re.compile(r"\bfont-weight-bold\b")),
    ("font-weight-normal", re.compile(r"\bfont-weight-normal\b")),
    ("font-weight-light", re.compile(r"\bfont-weight-light\b")),
    ("sr-only", re.compile(r"\bsr-only\b")),
    ("badge-", re.compile(r"\bbadge-(primary|secondary|success|danger|warning|info|light|dark)\b")),
    ("close", re.compile(r"(?<!\w)\.close(?!\w)")),
    ("data-toggle", re.compile(r"\bdata-toggle\b")),
    ("data-dismiss", re.compile(r"\bdata-dismiss\b")),
    ("data-target", re.compile(r"\bdata-target\b")),
    ("form-group", re.compile(r"\bform-group\b")),
    ("custom-control", re.compile(r"\bcustom-control\b")),
    ("custom-checkbox", re.compile(r"\bcustom-checkbox\b")),
    ("custom-radio", re.compile(r"\bcustom-radio\b")),
    ("custom-select", re.compile(r"\bcustom-select\b")),
    ("no-gutters", re.compile(r"\bno-gutters\b")),
    ("media", re.compile(r"(?<!\w)\.media(?!\w)")),
    ("font-italic", re.compile(r"\bfont-italic\b")),
]


def parse_scss_file(path: str, content: str) -> ScssFileInfo:
    """Parse a SCSS file and detect Bootstrap 4 classes that need migration."""
    info = ScssFileInfo(path=path, raw_content=content)

    seen: set[str] = set()
    for class_name, pattern in BS4_PATTERNS:
        if pattern.search(content):
            if class_name not in seen:
                info.bs4_classes.append(class_name)
                seen.add(class_name)

    return info
