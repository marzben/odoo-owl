"""Parser for __manifest__.py files using ast stdlib."""

from __future__ import annotations

import ast

from ..models import ManifestInfo


def parse_manifest_file(path: str, content: str) -> ManifestInfo:
    """Parse a __manifest__.py file and extract asset declarations."""
    info = ManifestInfo(path=path, raw_content=content)

    try:
        tree = ast.parse(content)
    except SyntaxError:
        return info

    # The manifest is a single dict expression at module level
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Dict):
            _extract_manifest_dict(node.value, info)
            break

    return info


def _extract_manifest_dict(node: ast.Dict, info: ManifestInfo) -> None:
    """Extract relevant fields from the manifest dict."""
    for key, value in zip(node.keys, node.values):
        if not isinstance(key, ast.Constant):
            continue

        key_str = key.value

        if key_str == "name" and isinstance(value, ast.Constant):
            info.name = str(value.value)

        elif key_str == "version" and isinstance(value, ast.Constant):
            info.version = str(value.value)

        elif key_str == "qweb":
            info.has_qweb_key = True
            if isinstance(value, ast.List):
                for elt in value.elts:
                    if isinstance(elt, ast.Constant):
                        info.qweb_files.append(str(elt.value))

        elif key_str == "assets" and isinstance(value, ast.Dict):
            _extract_assets(value, info)


def _extract_assets(node: ast.Dict, info: ManifestInfo) -> None:
    """Extract the assets dict from the manifest."""
    for key, value in zip(node.keys, node.values):
        if not isinstance(key, ast.Constant):
            continue

        bundle_name = str(key.value)
        files: list[str] = []

        if isinstance(value, ast.List):
            for elt in value.elts:
                if isinstance(elt, ast.Constant):
                    files.append(str(elt.value))
                elif isinstance(elt, ast.Tuple) and len(elt.elts) >= 2:
                    # Handle ('include'/'prepend', 'bundle_name') tuples
                    parts = []
                    for part in elt.elts:
                        if isinstance(part, ast.Constant):
                            parts.append(str(part.value))
                    if parts:
                        files.append(f"({', '.join(parts)})")

        info.assets[bundle_name] = files
