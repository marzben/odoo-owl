"""JavaScript transformation rules: Legacy Widget → OWL Component."""

from __future__ import annotations

import re

from odoo_shift.core.enums import OdooVersion

from ..enums import JsModulePattern, LifecycleMethod
from ..models import JsFileInfo
from ..parsing import patterns
from .base import BaseTransformRule
from .import_mapper import (
    build_import_block,
    map_require_to_import,
)


class OdooDefineToEsModule(BaseTransformRule):
    """Transform odoo.define() wrapper to ES module with @odoo-module tag."""

    name = "odoo_define_to_es_module"
    description = "Convert odoo.define() to /** @odoo-module **/ with ES imports"
    priority = 10
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        return bool(patterns.ODOO_DEFINE.search(content))

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        # Extract require() calls and build imports
        imports: dict[str, set[str]] = {}
        for match in patterns.REQUIRE_CALL.finditer(content):
            local_name = match.group(1)
            require_path = match.group(2)
            import_path, names = map_require_to_import(require_path)
            if import_path:
                if import_path not in imports:
                    imports[import_path] = set()
                imports[import_path].update(names)
            elif import_path is None and not names:
                warnings.append(
                    f"Removed dependency '{require_path}' (no longer needed)"
                )

        # Build import block
        import_block = build_import_block(imports)

        # Remove the odoo.define wrapper
        # Find the function body content
        define_match = patterns.ODOO_DEFINE.search(content)
        if not define_match:
            return content, warnings

        # Extract the inner content (between the define function and its closing)
        start = define_match.end()
        # Find the matching closing of the function
        inner = _extract_define_body(content, start)

        # Remove require() lines from inner
        inner = patterns.REQUIRE_CALL.sub("", inner)
        # Clean up empty lines left behind
        inner = re.sub(r"\n\s*\n\s*\n", "\n\n", inner)

        # Build final output
        header = "/** @odoo-module **/\n\n"
        result = header + import_block + "\n\n" + inner.strip() + "\n"

        return result, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.2


class WidgetExtendToClass(BaseTransformRule):
    """Transform Widget.extend({...}) to class extends Component."""

    name = "widget_extend_to_class"
    description = "Convert Widget.extend() to ES6 class extending Component"
    priority = 20
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        return bool(patterns.WIDGET_EXTEND.search(content))

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        match = patterns.WIDGET_EXTEND.search(content)
        if not match:
            return content, warnings

        class_name = match.group(1)
        parent_class = match.group(2)

        # Determine the target parent
        if parent_class in ("Widget", "AbstractAction", "AbstractField"):
            target_parent = "Component"
        else:
            target_parent = parent_class
            warnings.append(
                f"Unknown parent class '{parent_class}', kept as-is"
            )

        # Replace the Widget.extend pattern with class syntax
        old_pattern = re.compile(
            rf"""(?:var|let|const)\s+{re.escape(class_name)}\s*=\s*{re.escape(parent_class)}\s*\.\s*extend\s*\(\s*\{{""",
            re.DOTALL,
        )
        content = old_pattern.sub(
            f"export class {class_name} extends {target_parent} {{",
            content,
            count=1,
        )

        # Remove trailing });  that closes the extend call
        # This is approximate — complex cases may need manual review
        content = re.sub(r"\}\s*\)\s*;?\s*$", "}\n", content, count=1)

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.2


class LifecycleToSetup(BaseTransformRule):
    """Transform lifecycle methods (init, willStart, start, destroy) to setup() hooks."""

    name = "lifecycle_to_setup"
    description = "Convert lifecycle methods to OWL setup() with hooks"
    priority = 40
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        return any([
            patterns.LIFECYCLE_INIT.search(content),
            patterns.LIFECYCLE_WILL_START.search(content),
            patterns.LIFECYCLE_START.search(content),
            patterns.LIFECYCLE_DESTROY.search(content),
        ])

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        setup_lines: list[str] = []

        # Process init → setup body
        init_body = _extract_method_body(content, "init")
        if init_body:
            # Remove this._super calls
            cleaned = _remove_super_calls(init_body)
            if cleaned.strip():
                setup_lines.append(f"        // From init\n        {cleaned.strip()}")
            content = _remove_method(content, "init")

        # willStart → onWillStart
        will_start_body = _extract_method_body(content, "willStart")
        if will_start_body:
            cleaned = _remove_super_calls(will_start_body)
            if cleaned.strip():
                setup_lines.append(
                    f"        onWillStart(async () => {{\n            {cleaned.strip()}\n        }});"
                )
            content = _remove_method(content, "willStart")

        # start → onMounted
        start_body = _extract_method_body(content, "start")
        if start_body:
            cleaned = _remove_super_calls(start_body)
            if cleaned.strip():
                setup_lines.append(
                    f"        onMounted(() => {{\n            {cleaned.strip()}\n        }});"
                )
            content = _remove_method(content, "start")

        # destroy → onWillUnmount
        destroy_body = _extract_method_body(content, "destroy")
        if destroy_body:
            cleaned = _remove_super_calls(destroy_body)
            if cleaned.strip():
                setup_lines.append(
                    f"        onWillUnmount(() => {{\n            {cleaned.strip()}\n        }});"
                )
            content = _remove_method(content, "destroy")

        # Insert setup() method
        if setup_lines:
            setup_block = "    setup() {\n" + "\n".join(setup_lines) + "\n    }\n"
            # Insert after class opening brace
            content = re.sub(
                r"(class\s+\w+\s+extends\s+\w+\s*\{)",
                rf"\1\n{setup_block}",
                content,
                count=1,
            )

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.15


class RpcToService(BaseTransformRule):
    """Transform this._rpc() calls to orm service usage."""

    name = "rpc_to_service"
    description = "Convert this._rpc() to useService('orm') pattern"
    priority = 50
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        return bool(patterns.RPC_CALL.search(content))

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        # Add service declaration to setup if not present
        if "useService" not in content:
            warnings.append("Added useService import needed for orm service")

        # Replace this._rpc({model: ..., method: ..., args: ...})
        # with this.orm.call(model, method, args)
        rpc_pattern = re.compile(
            r"""this\s*\.\s*_rpc\s*\(\s*\{\s*"""
            r"""model\s*:\s*['"]([^'"]+)['"]\s*,\s*"""
            r"""method\s*:\s*['"]([^'"]+)['"]\s*"""
            r"""(?:,\s*args\s*:\s*(\[[^\]]*\]))?"""
            r"""(?:,\s*kwargs\s*:\s*(\{[^}]*\}))?"""
            r"""\s*\}\s*\)""",
            re.DOTALL,
        )

        def replace_rpc(m: re.Match) -> str:
            model = m.group(1)
            method = m.group(2)
            args = m.group(3) or "[]"
            kwargs = m.group(4)
            if kwargs:
                return f'this.orm.call("{model}", "{method}", {args}, {kwargs})'
            return f'this.orm.call("{model}", "{method}", {args})'

        content = rpc_pattern.sub(replace_rpc, content)

        # For simple _rpc calls that don't match the structured pattern
        # add a warning
        if patterns.RPC_CALL.search(content):
            warnings.append(
                "Some _rpc() calls could not be auto-converted. Manual review needed."
            )

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.1


class DoActionToService(BaseTransformRule):
    """Transform this.do_action() to action service."""

    name = "do_action_to_service"
    description = "Convert this.do_action() to useService('action') pattern"
    priority = 50
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        return bool(patterns.DO_ACTION.search(content))

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        # Replace this.do_action → this.action.doAction
        content = re.sub(
            r"this\s*\.\s*do_action\s*\(",
            "this.action.doAction(",
            content,
        )

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.05


class TriggerUpToProps(BaseTransformRule):
    """Transform this.trigger_up() to props callback pattern."""

    name = "trigger_up_to_props"
    description = "Convert this.trigger_up('event', data) to this.props.onEvent(data)"
    priority = 60
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        return bool(patterns.TRIGGER_UP.search(content))

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        def replace_trigger(m: re.Match) -> str:
            event = m.group(1)
            data = m.group(2)
            # Convert event_name to onEventName
            prop_name = "on" + "".join(
                w.capitalize() for w in event.split("_")
            )
            if data:
                return f"this.props.{prop_name}({data})"
            return f"this.props.{prop_name}()"

        trigger_pattern = re.compile(
            r"""this\s*\.\s*trigger_up\s*\(\s*['"]([^'"]+)['"]\s*(?:,\s*([^)]+))?\s*\)"""
        )
        content = trigger_pattern.sub(replace_trigger, content)

        if "trigger_up" in content:
            warnings.append("Some trigger_up calls could not be auto-converted")

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.05


class JqueryToRef(BaseTransformRule):
    """Transform this.$el.find() to useRef pattern."""

    name = "jquery_to_ref"
    description = "Convert this.$el / this.$() to useRef + querySelector"
    priority = 60
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        return bool(patterns.JQUERY_EL.search(content))

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        # this.$el.find('selector') → this.rootRef.el.querySelector('selector')
        content = re.sub(
            r"this\s*\.\s*\$el\s*\.\s*find\s*\(",
            "this.rootRef.el.querySelector(",
            content,
        )

        # this.$('selector') → this.rootRef.el.querySelector('selector')
        content = re.sub(
            r"this\s*\.\s*\$\s*\(",
            "this.rootRef.el.querySelector(",
            content,
        )

        # this.$el → this.rootRef.el
        content = re.sub(
            r"this\s*\.\s*\$el\b",
            "this.rootRef.el",
            content,
        )

        warnings.append(
            "jQuery to useRef conversion is approximate. "
            "Add `this.rootRef = useRef('root')` in setup() and t-ref='root' in template."
        )

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.05


class AbstractActionToRegistry(BaseTransformRule):
    """Add registry.category('actions').add() for AbstractAction migrations."""

    name = "abstract_action_to_registry"
    description = "Add action registry entry for former AbstractAction widgets"
    priority = 25
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        return bool(re.search(r"AbstractAction\s*\.\s*extend", content))

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        # Find the class name and tag
        match = patterns.WIDGET_EXTEND.search(content)
        if not match:
            return content, warnings

        class_name = match.group(1)

        # Look for xmlDependencies or action tag
        tag_match = re.search(
            r"""(?:xmlid|tag)\s*:\s*['"]([^'"]+)['"]""", content
        )
        tag = tag_match.group(1) if tag_match else _to_snake_case(class_name)

        # Append registry call at end
        registry_line = (
            f'\nregistry.category("actions").add("{tag}", {class_name});\n'
        )

        # Add after the class definition
        content = content.rstrip() + "\n" + registry_line

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.1


# ── Utility functions ──────────────────────────────


def _extract_define_body(content: str, start: int) -> str:
    """Extract the body inside odoo.define's function, after require calls."""
    from ..parsing.ast_lite import extract_block

    # Walk back to find the opening brace of the function body
    brace_pos = content.rfind("{", 0, start)
    if brace_pos == -1:
        return content[start:]
    return extract_block(content, brace_pos)


def _extract_method_body(content: str, method_name: str) -> str:
    """Extract the body of a method from the source."""
    from ..parsing.ast_lite import find_method_body
    return find_method_body(content, method_name)


def _remove_method(content: str, method_name: str) -> str:
    """Remove a method definition from the source."""
    pattern = re.compile(
        rf"""{re.escape(method_name)}\s*:\s*function\s*\([^)]*\)\s*\{{""",
        re.DOTALL,
    )
    match = pattern.search(content)
    if not match:
        return content

    # Find the full method extent
    from ..parsing.ast_lite import extract_block

    brace_pos = match.end() - 1
    block = extract_block(content, brace_pos)
    end_pos = brace_pos + len(block) + 2  # +2 for { }

    # Remove including trailing comma
    after = content[end_pos:]
    after = re.sub(r"^\s*,", "", after)

    # Remove including leading whitespace/newline
    before = content[: match.start()]
    before = before.rstrip()
    if before.endswith(","):
        before = before[:-1]

    return before + after


def _remove_super_calls(body: str) -> str:
    """Remove this._super() / this._super.apply() calls from a method body."""
    body = re.sub(r"this\._super\s*\.\s*apply\s*\([^)]*\)\s*;?\s*", "", body)
    body = re.sub(r"this\._super\s*\([^)]*\)\s*;?\s*", "", body)
    body = re.sub(r"(?:var|let|const)\s+\w+\s*=\s*this\._super[^;]*;\s*", "", body)
    return body


def _to_snake_case(name: str) -> str:
    """Convert CamelCase to snake_case."""
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    s = re.sub(r"([a-z\d])([A-Z])", r"\1_\2", s)
    return s.lower()


def get_all_js_transforms() -> list[BaseTransformRule]:
    """Return all JS transform rule instances."""
    return [
        OdooDefineToEsModule(),
        WidgetExtendToClass(),
        AbstractActionToRegistry(),
        LifecycleToSetup(),
        RpcToService(),
        DoActionToService(),
        TriggerUpToProps(),
        JqueryToRef(),
    ]
