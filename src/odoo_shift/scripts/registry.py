"""Script registry for discovering and loading migration scripts."""

from __future__ import annotations

import importlib
import importlib.util
import logging
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from odoo_shift.core.enums import OdooVersion

from .base_script import BaseMigrationScript

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

# Mapping version hop to directory name
_VERSION_HOP_DIRS = {
    (OdooVersion.V12, OdooVersion.V13): "v12_to_v13",
    (OdooVersion.V13, OdooVersion.V14): "v13_to_v14",
    (OdooVersion.V14, OdooVersion.V15): "v14_to_v15",
    (OdooVersion.V15, OdooVersion.V16): "v15_to_v16",
    (OdooVersion.V16, OdooVersion.V17): "v16_to_v17",
    (OdooVersion.V17, OdooVersion.V18): "v17_to_v18",
    (OdooVersion.V18, OdooVersion.V19): "v18_to_v19",
}

# Ordered versions for multi-hop resolution
_VERSION_ORDER = [
    OdooVersion.V12, OdooVersion.V13, OdooVersion.V14, OdooVersion.V15,
    OdooVersion.V16, OdooVersion.V17, OdooVersion.V18, OdooVersion.V19,
]


class ScriptRegistry:
    """Discovers and loads migration scripts.

    Scripts are looked up in:
    1. Built-in scripts (scripts/builtins/)
    2. Custom paths provided at runtime
    """

    def __init__(self) -> None:
        self._scripts: dict[tuple[OdooVersion, OdooVersion], list[BaseMigrationScript]] = {}
        self._custom_paths: list[Path] = []

    def discover_builtins(self) -> None:
        """Load built-in scripts from the builtins/ directory."""
        builtins_dir = Path(__file__).parent / "builtins"
        if not builtins_dir.exists():
            return
        self._discover_from_dir(builtins_dir)

    def discover_from_path(self, path: Path) -> None:
        """Load scripts from a custom directory.

        Expected structure:
            path/
                v15_to_v16/
                    base.py
                    account.py
                v16_to_v17/
                    ...
        """
        if not path.exists():
            logger.warning("Script path does not exist: %s", path)
            return
        self._custom_paths.append(path)
        self._discover_from_dir(path)

    def _discover_from_dir(self, base_dir: Path) -> None:
        """Discover scripts in a directory organized by version hop."""
        for hop, dir_name in _VERSION_HOP_DIRS.items():
            hop_dir = base_dir / dir_name
            if not hop_dir.exists():
                continue

            for py_file in sorted(hop_dir.glob("*.py")):
                if py_file.name.startswith("_"):
                    continue
                scripts = self._load_scripts_from_file(py_file, hop)
                if scripts:
                    self._scripts.setdefault(hop, []).extend(scripts)
                    logger.debug(
                        "Loaded %d scripts from %s for %s->%s",
                        len(scripts), py_file.name, hop[0].value, hop[1].value,
                    )

    def _load_scripts_from_file(
        self, path: Path, hop: tuple[OdooVersion, OdooVersion]
    ) -> list[BaseMigrationScript]:
        """Load all BaseMigrationScript subclasses from a Python file."""
        module_name = f"oshift_script_{hop[0].value}_{hop[1].value}_{path.stem}"
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            return []

        try:
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)
        except Exception as exc:
            logger.warning("Failed to load script %s: %s", path, exc)
            return []

        scripts: list[BaseMigrationScript] = []
        for attr_name in dir(module):
            attr = getattr(module, attr_name)
            if (
                isinstance(attr, type)
                and issubclass(attr, BaseMigrationScript)
                and attr is not BaseMigrationScript
                and attr.module  # Must have a module name set
            ):
                instance = attr()
                instance.source_version = hop[0]
                instance.target_version = hop[1]
                scripts.append(instance)

        return scripts

    def get_scripts(
        self, source: OdooVersion, target: OdooVersion
    ) -> list[BaseMigrationScript]:
        """Get scripts for a single version hop."""
        return self._scripts.get((source, target), [])

    def get_scripts_multi_hop(
        self, source: OdooVersion, target: OdooVersion
    ) -> list[tuple[OdooVersion, OdooVersion, list[BaseMigrationScript]]]:
        """Get scripts for all hops in a multi-version migration.

        Returns: [(source_v, target_v, scripts), ...] for each intermediate hop.
        """
        try:
            src_idx = _VERSION_ORDER.index(source)
            tgt_idx = _VERSION_ORDER.index(target)
        except ValueError:
            return []

        if src_idx >= tgt_idx:
            return []

        result = []
        for i in range(src_idx, tgt_idx):
            hop_src = _VERSION_ORDER[i]
            hop_tgt = _VERSION_ORDER[i + 1]
            scripts = self.get_scripts(hop_src, hop_tgt)
            result.append((hop_src, hop_tgt, scripts))

        return result

    def list_all(self) -> dict[str, list[str]]:
        """List all registered scripts grouped by version hop."""
        result: dict[str, list[str]] = {}
        for (src, tgt), scripts in sorted(self._scripts.items(), key=lambda x: x[0][0].value):
            key = f"{src.value}->{tgt.value}"
            result[key] = [f"{s.module} ({s.__class__.__name__})" for s in scripts]
        return result
