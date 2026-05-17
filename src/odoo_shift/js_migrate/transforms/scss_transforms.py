"""SCSS transformation rules: Bootstrap 4 → Bootstrap 5."""

from __future__ import annotations

import re

from odoo_shift.core.enums import OdooVersion

from .base import BaseTransformRule

# Complete BS4 → BS5 class mapping
BS4_TO_BS5: dict[str, str] = {
    # Spacing: left/right → start/end
    "ml-": "ms-",
    "mr-": "me-",
    "pl-": "ps-",
    "pr-": "pe-",
    "ml-auto": "ms-auto",
    "mr-auto": "me-auto",
    # Float
    "float-left": "float-start",
    "float-right": "float-end",
    # Text alignment
    "text-left": "text-start",
    "text-right": "text-end",
    # Font weight
    "font-weight-bold": "fw-bold",
    "font-weight-bolder": "fw-bolder",
    "font-weight-normal": "fw-normal",
    "font-weight-light": "fw-light",
    "font-weight-lighter": "fw-lighter",
    "font-italic": "fst-italic",
    # Accessibility
    "sr-only": "visually-hidden",
    "sr-only-focusable": "visually-hidden-focusable",
    # Badges (badge-X → bg-X)
    "badge-primary": "bg-primary",
    "badge-secondary": "bg-secondary",
    "badge-success": "bg-success",
    "badge-danger": "bg-danger",
    "badge-warning": "bg-warning text-dark",
    "badge-info": "bg-info",
    "badge-light": "bg-light text-dark",
    "badge-dark": "bg-dark",
    # Close button
    "close": "btn-close",
    # Forms
    "form-group": "mb-3",
    "form-row": "row g-3",
    "custom-control": "form-check",
    "custom-checkbox": "form-check",
    "custom-radio": "form-check",
    "custom-control-input": "form-check-input",
    "custom-control-label": "form-check-label",
    "custom-select": "form-select",
    "custom-file": "form-control",
    "custom-range": "form-range",
    # Grid
    "no-gutters": "g-0",
    # Media object (removed in BS5)
    "media": "d-flex",
    "media-body": "flex-grow-1 ms-3",
    # Misc
    "badge-pill": "rounded-pill",
    "embed-responsive": "ratio",
    "embed-responsive-16by9": "ratio-16x9",
    "embed-responsive-4by3": "ratio-4x3",
}

# Data attribute transformations
DATA_ATTR_MAP: dict[str, str] = {
    "data-toggle": "data-bs-toggle",
    "data-dismiss": "data-bs-dismiss",
    "data-target": "data-bs-target",
    "data-ride": "data-bs-ride",
    "data-slide": "data-bs-slide",
    "data-slide-to": "data-bs-slide-to",
    "data-parent": "data-bs-parent",
    "data-display": "data-bs-display",
    "data-backdrop": "data-bs-backdrop",
    "data-keyboard": "data-bs-keyboard",
    "data-focus": "data-bs-focus",
    "data-interval": "data-bs-interval",
    "data-spy": "data-bs-spy",
    "data-offset": "data-bs-offset",
    "data-content": "data-bs-content",
    "data-placement": "data-bs-placement",
    "data-trigger": "data-bs-trigger",
    "data-delay": "data-bs-delay",
}


class BootstrapClassMigration(BaseTransformRule):
    """Migrate Bootstrap 4 utility classes to Bootstrap 5."""

    name = "bootstrap_class_migration"
    description = "Convert BS4 utility classes to BS5 equivalents"
    priority = 30
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        for old_class in BS4_TO_BS5:
            if old_class in content:
                return True
        return False

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        changes = 0

        # Handle spacing classes with numbers: ml-3 → ms-3
        for prefix in ("ml-", "mr-", "pl-", "pr-"):
            bs5_prefix = BS4_TO_BS5[prefix]
            pattern = re.compile(rf"\b{re.escape(prefix)}(\d+)\b")
            new_content = pattern.sub(rf"{bs5_prefix}\1", content)
            if new_content != content:
                changes += len(pattern.findall(content))
                content = new_content

        # Handle exact class replacements
        for old, new in BS4_TO_BS5.items():
            if "-" in old and not old.endswith("-"):
                # Exact match (not a prefix)
                pattern = re.compile(rf"\b{re.escape(old)}\b")
                new_content = pattern.sub(new, content)
                if new_content != content:
                    changes += len(pattern.findall(content))
                    content = new_content

        if changes:
            warnings.append(f"Migrated {changes} Bootstrap class(es) from BS4 to BS5")

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.15


class DataAttributeMigration(BaseTransformRule):
    """Migrate data-* attributes to data-bs-* for Bootstrap 5."""

    name = "data_attribute_migration"
    description = "Convert data-toggle/dismiss/target to data-bs-* equivalents"
    priority = 35
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        for old_attr in DATA_ATTR_MAP:
            if old_attr in content:
                return True
        return False

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        changes = 0

        for old_attr, new_attr in DATA_ATTR_MAP.items():
            pattern = re.compile(rf'\b{re.escape(old_attr)}=')
            new_content = pattern.sub(f"{new_attr}=", content)
            if new_content != content:
                changes += len(pattern.findall(content))
                content = new_content

        if changes:
            warnings.append(
                f"Migrated {changes} data attribute(s) to BS5 format"
            )

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.1


def get_all_scss_transforms() -> list[BaseTransformRule]:
    """Return all SCSS/CSS transform rule instances."""
    return [
        BootstrapClassMigration(),
        DataAttributeMigration(),
    ]
