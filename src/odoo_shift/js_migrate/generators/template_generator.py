"""QWeb template generator for migrated templates."""

from __future__ import annotations

from ..models import QwebFileInfo
from ..transforms.qweb_transforms import get_all_qweb_transforms
from odoo_shift.core.enums import OdooVersion


def generate_migrated_template(
    info: QwebFileInfo,
    source_version: OdooVersion = OdooVersion.V15,
    target_version: OdooVersion = OdooVersion.V16,
) -> tuple[str, list[str]]:
    """Generate a migrated QWeb template from the parsed info.

    Applies all applicable QWeb transform rules and returns the result.

    Returns:
        Tuple of (generated_content, warnings).
    """
    content = info.raw_content
    all_warnings: list[str] = []

    rules = get_all_qweb_transforms(source_version, target_version)
    for rule in sorted(rules, key=lambda r: r.priority):
        if rule.applies_to(content):
            content, warnings = rule.apply(content)
            all_warnings.extend(warnings)

    return content, all_warnings
