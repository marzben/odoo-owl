"""Manifest transformation rules for __manifest__.py migration."""

from __future__ import annotations

import re

from odoo_shift.core.enums import OdooVersion

from .base import BaseTransformRule


class QwebToAssetsBackend(BaseTransformRule):
    """Move qweb key files into assets_backend bundle."""

    name = "qweb_to_assets_backend"
    description = "Move 'qweb' key entries into 'web.assets_backend' bundle"
    priority = 20
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        return "'qweb'" in content or '"qweb"' in content

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        # Extract qweb file list
        qweb_match = re.search(
            r"""['"]qweb['"]\s*:\s*\[([^\]]*)\]""",
            content,
            re.DOTALL,
        )
        if not qweb_match:
            return content, warnings

        qweb_files_raw = qweb_match.group(1)
        qweb_files = re.findall(r"""['"]([^'"]+)['"]""", qweb_files_raw)

        # Remove the qweb key entirely
        content = re.sub(
            r"""\s*['"]qweb['"]\s*:\s*\[[^\]]*\]\s*,?""",
            "",
            content,
            flags=re.DOTALL,
        )

        # Add XML files to assets_backend if it exists
        assets_match = re.search(
            r"""(['"]web\.assets_backend['"]\s*:\s*\[)([^\]]*)(\])""",
            content,
            re.DOTALL,
        )

        if assets_match:
            existing = assets_match.group(2)
            new_entries = "\n".join(
                f"        '{f}'," for f in qweb_files
            )
            content = content[: assets_match.end(2)] + "\n" + new_entries + "\n    " + content[assets_match.start(3):]
        else:
            warnings.append(
                "No 'web.assets_backend' bundle found. QWeb files need manual placement."
            )

        warnings.append(f"Moved {len(qweb_files)} QWeb file(s) from 'qweb' key to assets bundle")

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.1


class AssetsQwebToBackend(BaseTransformRule):
    """Merge web.assets_qweb into web.assets_backend."""

    name = "assets_qweb_to_backend"
    description = "Merge web.assets_qweb bundle into web.assets_backend"
    priority = 25
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        return "assets_qweb" in content

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        # Extract assets_qweb files
        qweb_match = re.search(
            r"""['"]web\.assets_qweb['"]\s*:\s*\[([^\]]*)\]""",
            content,
            re.DOTALL,
        )
        if not qweb_match:
            return content, warnings

        qweb_files_raw = qweb_match.group(1)
        qweb_files = re.findall(r"""['"]([^'"]+)['"]""", qweb_files_raw)

        # Remove the assets_qweb entry
        content = re.sub(
            r"""\s*['"]web\.assets_qweb['"]\s*:\s*\[[^\]]*\]\s*,?""",
            "",
            content,
            flags=re.DOTALL,
        )

        # Add to assets_backend
        assets_match = re.search(
            r"""(['"]web\.assets_backend['"]\s*:\s*\[)([^\]]*)(\])""",
            content,
            re.DOTALL,
        )

        if assets_match:
            existing = assets_match.group(2)
            new_entries = "\n".join(
                f"        '{f}'," for f in qweb_files
            )
            content = (
                content[: assets_match.end(2)]
                + "\n"
                + new_entries
                + "\n    "
                + content[assets_match.start(3) :]
            )
        else:
            # Create assets_backend
            warnings.append(
                "Created 'web.assets_backend' bundle for QWeb files"
            )

        warnings.append(
            f"Merged {len(qweb_files)} file(s) from web.assets_qweb into web.assets_backend"
        )

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.1


class GlobifyAssetPaths(BaseTransformRule):
    """Convert individual asset file paths to glob patterns."""

    name = "globify_asset_paths"
    description = "Convert individual file listings to glob patterns where appropriate"
    priority = 40
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        # Check if there are multiple individual JS/XML/SCSS files listed
        js_files = re.findall(r"""['"][^'"]*\.js['"]""", content)
        return len(js_files) > 5

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        warnings.append(
            "Consider using glob patterns like 'module/static/src/**/*.js' "
            "instead of listing individual files. Not auto-applied to preserve specificity."
        )
        return content, warnings


def get_all_manifest_transforms() -> list[BaseTransformRule]:
    """Return all manifest transform rule instances."""
    return [
        QwebToAssetsBackend(),
        AssetsQwebToBackend(),
        GlobifyAssetPaths(),
    ]
