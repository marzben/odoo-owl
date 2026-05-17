"""SCSS generator for migrated stylesheets."""

from __future__ import annotations

from ..models import ScssFileInfo
from ..transforms.scss_transforms import get_all_scss_transforms


def generate_migrated_scss(info: ScssFileInfo) -> tuple[str, list[str]]:
    """Generate migrated SCSS from the parsed info.

    Applies Bootstrap 4 → 5 class migrations.

    Returns:
        Tuple of (generated_content, warnings).
    """
    content = info.raw_content
    all_warnings: list[str] = []

    rules = get_all_scss_transforms()
    for rule in sorted(rules, key=lambda r: r.priority):
        if rule.applies_to(content):
            content, warnings = rule.apply(content)
            all_warnings.extend(warnings)

    return content, all_warnings
