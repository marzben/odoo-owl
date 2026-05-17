"""Manifest generator for migrated __manifest__.py files."""

from __future__ import annotations

from ..models import ManifestInfo
from ..transforms.manifest_transforms import get_all_manifest_transforms


def generate_migrated_manifest(info: ManifestInfo) -> tuple[str, list[str]]:
    """Generate a migrated __manifest__.py from the parsed info.

    Applies manifest transformation rules (qweb → assets_backend, etc).

    Returns:
        Tuple of (generated_content, warnings).
    """
    content = info.raw_content
    all_warnings: list[str] = []

    rules = get_all_manifest_transforms()
    for rule in sorted(rules, key=lambda r: r.priority):
        if rule.applies_to(content):
            content, warnings = rule.apply(content)
            all_warnings.extend(warnings)

    return content, all_warnings
