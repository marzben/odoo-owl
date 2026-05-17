"""Multi-hop migration pipeline orchestrator."""

from __future__ import annotations

from pathlib import Path

from odoo_shift.core.enums import OdooVersion

from .engine import JsTransformEngine
from .models import JsMigrationReport, JsTransformResult
from .rules.registry import JsVersionRegistry


class JsMigrationPipeline:
    """Orchestrates multi-hop JS migration through version steps.

    Given a source and target version, chains the appropriate transform
    engines for each intermediate version hop.
    """

    def __init__(
        self,
        source_version: OdooVersion,
        target_version: OdooVersion,
    ) -> None:
        self.source_version = source_version
        self.target_version = target_version
        self.registry = JsVersionRegistry()

    def migrate_file(self, path: str, content: str) -> JsTransformResult:
        """Migrate a single file through all version hops.

        The file content is passed through each hop's engine sequentially.
        """
        hops = self.registry.get_all_rules_for_migration(
            self.source_version, self.target_version
        )

        current_content = content
        all_warnings: list[str] = []
        total_confidence = 1.0

        for (src_ver, tgt_ver), rules in hops:
            engine = JsTransformEngine(src_ver, tgt_ver, rules)
            result = engine.transform_file(path, current_content)
            current_content = result.generated_code
            all_warnings.extend(result.warnings)
            # Accumulate confidence multiplicatively
            total_confidence *= result.confidence

        return JsTransformResult(
            source_path=path,
            target_path=path,
            transform_type=result.transform_type if hops else _detect_type(path),
            generated_code=current_content,
            confidence=total_confidence,
            needs_manual_review=total_confidence < 0.8,
            warnings=all_warnings,
        )

    def migrate_module(
        self,
        module_path: Path,
        output_path: Path | None = None,
        dry_run: bool = False,
    ) -> JsMigrationReport:
        """Migrate a complete Odoo module directory.

        Finds all JS, XML, SCSS, and manifest files and migrates them.

        Args:
            module_path: Path to the module directory.
            output_path: Where to write migrated files. If None, dry-run mode.
            dry_run: If True, don't write files.

        Returns:
            Complete migration report.
        """
        report = JsMigrationReport(
            source_version=self.source_version,
            target_version=self.target_version,
            module_name=module_path.name,
        )

        # Collect files to migrate
        files = self._collect_files(module_path)
        report.total_files = len(files)

        for file_path in files:
            content = file_path.read_text(encoding="utf-8", errors="replace")
            rel_path = str(file_path.relative_to(module_path))

            result = self.migrate_file(rel_path, content)

            # Categorize result
            if result.confidence >= 0.8:
                report.auto_migrated += 1
            elif result.confidence >= 0.5:
                report.needs_review += 1
            else:
                report.failed += 1

            report.results.append(result)

            # Write output if not dry-run
            if not dry_run and output_path:
                out_file = output_path / rel_path
                out_file.parent.mkdir(parents=True, exist_ok=True)
                out_file.write_text(result.generated_code, encoding="utf-8")

        return report

    def _collect_files(self, module_path: Path) -> list[Path]:
        """Collect all migratable files from a module directory."""
        files: list[Path] = []

        # JS files
        static_src = module_path / "static" / "src"
        if static_src.exists():
            files.extend(static_src.rglob("*.js"))
            files.extend(static_src.rglob("*.xml"))
            files.extend(static_src.rglob("*.scss"))
            files.extend(static_src.rglob("*.css"))

        # Also check for XML in the root (QWeb templates)
        for xml_dir in (module_path / "static" / "src" / "xml",):
            if xml_dir.exists():
                files.extend(xml_dir.rglob("*.xml"))

        # Manifest
        manifest = module_path / "__manifest__.py"
        if manifest.exists():
            files.append(manifest)

        # Deduplicate
        return sorted(set(files))


def _detect_type(path: str):
    """Detect transform type from file extension."""
    from .enums import TransformType

    suffix = Path(path).suffix.lower()
    if suffix == ".js":
        return TransformType.JS
    elif suffix == ".xml":
        return TransformType.QWEB
    elif suffix in (".scss", ".css"):
        return TransformType.SCSS
    elif Path(path).name == "__manifest__.py":
        return TransformType.MANIFEST
    return TransformType.JS
