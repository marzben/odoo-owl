"""OWL component code generator."""

from __future__ import annotations

from ..enums import LifecycleMethod
from ..models import JsFileInfo
from ..transforms.import_mapper import build_import_block, map_require_to_import


def generate_owl_component(info: JsFileInfo) -> str:
    """Generate a complete OWL component file from parsed JsFileInfo.

    This produces the final formatted output for a migrated component.
    """
    imports: dict[str, set[str]] = {}
    setup_lines: list[str] = []
    class_body_lines: list[str] = []

    # Always import Component
    _add_import(imports, "@odoo/owl", "Component")

    # Import hooks based on lifecycle methods
    if LifecycleMethod.WILL_START in info.lifecycle_methods:
        _add_import(imports, "@odoo/owl", "onWillStart")
    if LifecycleMethod.START in info.lifecycle_methods:
        _add_import(imports, "@odoo/owl", "onMounted")
    if LifecycleMethod.DESTROY in info.lifecycle_methods:
        _add_import(imports, "@odoo/owl", "onWillUnmount")

    # Import useService if RPC or action is used
    if info.has_rpc_calls or info.uses_do_action:
        _add_import(imports, "@web/core/utils/hooks", "useService")

    # Import registry for AbstractAction
    if info.parent_class == "AbstractAction":
        _add_import(imports, "@web/core/registry", "registry")

    # Map legacy dependencies to imports
    for dep in info.dependencies:
        path, names = map_require_to_import(dep)
        if path:
            for name in names:
                _add_import(imports, path, name)

    # Build setup() body
    if info.has_rpc_calls:
        setup_lines.append('this.orm = useService("orm");')
    if info.uses_do_action:
        setup_lines.append('this.action = useService("action");')

    # Lifecycle hooks
    if LifecycleMethod.WILL_START in info.lifecycle_methods:
        body = info.method_bodies.get("willStart", "// TODO: migrate willStart logic")
        setup_lines.append(f"onWillStart(async () => {{\n            {body}\n        }});")
    if LifecycleMethod.START in info.lifecycle_methods:
        body = info.method_bodies.get("start", "// TODO: migrate start logic")
        setup_lines.append(f"onMounted(() => {{\n            {body}\n        }});")
    if LifecycleMethod.DESTROY in info.lifecycle_methods:
        body = info.method_bodies.get("destroy", "// TODO: migrate destroy logic")
        setup_lines.append(f"onWillUnmount(() => {{\n            {body}\n        }});")

    # Init logic goes directly in setup
    if LifecycleMethod.INIT in info.lifecycle_methods:
        body = info.method_bodies.get("init", "")
        if body:
            setup_lines.insert(0, f"// From init()\n        {body}")

    # Build class body
    if info.template_name:
        class_body_lines.append(f'    static template = "{info.template_name}";')
        class_body_lines.append("")

    if setup_lines:
        setup_content = "\n        ".join(setup_lines)
        class_body_lines.append(f"    setup() {{\n        {setup_content}\n    }}")

    # Assemble the file
    parts: list[str] = []

    # Header
    parts.append("/** @odoo-module **/\n")

    # Imports
    import_block = build_import_block(imports)
    if import_block:
        parts.append(import_block)
        parts.append("")

    # Class definition
    class_name = info.class_name or "MyComponent"
    class_body = "\n".join(class_body_lines) if class_body_lines else "    // TODO: implement"
    parts.append(f"export class {class_name} extends Component {{")
    parts.append(class_body)
    parts.append("}")

    # Registry for actions
    if info.parent_class == "AbstractAction":
        tag = _class_to_tag(class_name)
        parts.append("")
        parts.append(f'registry.category("actions").add("{tag}", {class_name});')

    parts.append("")

    return "\n".join(parts)


def _add_import(imports: dict[str, set[str]], path: str, name: str) -> None:
    """Add an import name to the imports dict."""
    if path not in imports:
        imports[path] = set()
    imports[path].add(name)


def _class_to_tag(class_name: str) -> str:
    """Convert a class name to a registry tag."""
    import re
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", class_name)
    s = re.sub(r"([a-z\d])([A-Z])", r"\1_\2", s)
    return s.lower()
