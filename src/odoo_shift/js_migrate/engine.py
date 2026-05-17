"""Single-hop transform engine for JS migration."""

from __future__ import annotations

from pathlib import Path

from odoo_shift.core.enums import OdooVersion

from .enums import JsModulePattern, TransformType
from .models import JsFileInfo, JsTransformResult, QwebFileInfo, ScssFileInfo, ManifestInfo
from .parsing.js_parser import parse_js_file
from .parsing.qweb_parser import parse_qweb_file
from .parsing.scss_parser import parse_scss_file
from .parsing.manifest_parser import parse_manifest_file
from .generators.owl_generator import generate_owl_component
from .generators.template_generator import generate_migrated_template
from .generators.scss_generator import generate_migrated_scss
from .generators.manifest_generator import generate_migrated_manifest
from .transforms.base import BaseTransformRule


class JsTransformEngine:
    """Engine that applies transformation rules for a single version hop.

    Handles parsing, rule application, and code generation for all
    file types (JS, QWeb, SCSS, manifest).
    """

    def __init__(
        self,
        source_version: OdooVersion,
        target_version: OdooVersion,
        rules: list[BaseTransformRule] | None = None,
    ) -> None:
        self.source_version = source_version
        self.target_version = target_version
        self.rules = sorted(rules or [], key=lambda r: r.priority)

    def transform_js_file(self, path: str, content: str) -> JsTransformResult:
        """Transform a JavaScript file."""
        info = parse_js_file(path, content)
        result = JsTransformResult(
            source_path=path,
            target_path=path,
            transform_type=TransformType.JS,
        )

        # If already an ES module or OWL component, minimal work needed
        if info.pattern in (JsModulePattern.ES_MODULE, JsModulePattern.OWL_COMPONENT):
            result.generated_code = content
            result.confidence = 0.9
            result.review_notes.append("File already uses modern patterns")
            return result

        # For plain scripts without odoo.define, skip
        if info.pattern == JsModulePattern.PLAIN_SCRIPT:
            result.generated_code = content
            result.confidence = 0.5
            result.needs_manual_review = True
            result.review_notes.append("Plain script without odoo.define — may not need migration")
            return result

        # Apply transform rules
        transformed = content
        all_warnings: list[str] = []
        applied_confidence = 0.0

        js_rules = [r for r in self.rules if self._is_js_rule(r)]
        for rule in js_rules:
            if rule.applies_to(transformed):
                transformed, warnings = rule.apply(transformed)
                all_warnings.extend(warnings)
                applied_confidence += rule.confidence_contribution

        # If the major Widget.extend transform wasn't caught by rules,
        # use the full generator
        if info.pattern in (JsModulePattern.WIDGET_EXTEND, JsModulePattern.ABSTRACT_ACTION):
            if applied_confidence < 0.3:
                # Use the generator for a fresh generation
                transformed = generate_owl_component(info)
                applied_confidence = 0.6

        result.generated_code = transformed
        result.confidence = min(applied_confidence + 0.3, 1.0)
        result.warnings = all_warnings
        result.needs_manual_review = result.confidence < 0.8

        if result.needs_manual_review:
            result.review_notes.append(
                f"Confidence {result.confidence:.0%} — review generated code"
            )

        return result

    def transform_qweb_file(self, path: str, content: str) -> JsTransformResult:
        """Transform a QWeb XML template file."""
        info = parse_qweb_file(path, content)
        result = JsTransformResult(
            source_path=path,
            target_path=path,
            transform_type=TransformType.QWEB,
        )

        generated, warnings = generate_migrated_template(
            info, self.source_version, self.target_version
        )

        result.generated_code = generated
        result.warnings = warnings

        # Calculate confidence
        if not info.has_t_widget and not info.has_t_raw and not info.has_widget_props:
            result.confidence = 0.95  # No changes needed
        elif info.has_t_widget or info.has_t_raw:
            result.confidence = 0.75
        else:
            result.confidence = 0.8

        result.needs_manual_review = result.confidence < 0.8
        return result

    def transform_scss_file(self, path: str, content: str) -> JsTransformResult:
        """Transform a SCSS file."""
        info = parse_scss_file(path, content)
        result = JsTransformResult(
            source_path=path,
            target_path=path,
            transform_type=TransformType.SCSS,
        )

        generated, warnings = generate_migrated_scss(info)

        result.generated_code = generated
        result.warnings = warnings
        result.confidence = 0.9 if info.bs4_classes else 0.95
        result.needs_manual_review = result.confidence < 0.8
        return result

    def transform_manifest_file(self, path: str, content: str) -> JsTransformResult:
        """Transform a __manifest__.py file."""
        info = parse_manifest_file(path, content)
        result = JsTransformResult(
            source_path=path,
            target_path=path,
            transform_type=TransformType.MANIFEST,
        )

        generated, warnings = generate_migrated_manifest(info)

        result.generated_code = generated
        result.warnings = warnings
        result.confidence = 0.85 if info.has_qweb_key or "assets_qweb" in content else 0.95
        result.needs_manual_review = result.confidence < 0.8
        return result

    def transform_file(self, path: str, content: str) -> JsTransformResult:
        """Auto-detect file type and transform accordingly."""
        suffix = Path(path).suffix.lower()

        if suffix == ".js":
            return self.transform_js_file(path, content)
        elif suffix == ".xml":
            return self.transform_qweb_file(path, content)
        elif suffix in (".scss", ".css"):
            return self.transform_scss_file(path, content)
        elif Path(path).name == "__manifest__.py":
            return self.transform_manifest_file(path, content)
        else:
            # Unknown file type — pass through
            return JsTransformResult(
                source_path=path,
                target_path=path,
                transform_type=TransformType.JS,
                generated_code=content,
                confidence=1.0,
            )

    def _is_js_rule(self, rule: BaseTransformRule) -> bool:
        """Check if a rule is a JS-specific rule (vs QWeb/SCSS/manifest)."""
        from .transforms.js_transforms import (
            OdooDefineToEsModule,
            WidgetExtendToClass,
            LifecycleToSetup,
            RpcToService,
            DoActionToService,
            TriggerUpToProps,
            JqueryToRef,
            AbstractActionToRegistry,
        )

        js_types = (
            OdooDefineToEsModule,
            WidgetExtendToClass,
            LifecycleToSetup,
            RpcToService,
            DoActionToService,
            TriggerUpToProps,
            JqueryToRef,
            AbstractActionToRegistry,
        )
        return isinstance(rule, js_types)
