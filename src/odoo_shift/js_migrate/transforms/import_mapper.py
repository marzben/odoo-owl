"""Maps legacy require() paths to modern ES import paths."""

from __future__ import annotations

# Mapping from require('module.name') → (import_path, imported_names)
LEGACY_TO_ES_IMPORTS: dict[str, tuple[str, list[str]]] = {
    # Core OWL
    "web.Widget": ("@odoo/owl", ["Component"]),
    "web.AbstractAction": ("@odoo/owl", ["Component"]),
    "web.AbstractField": ("@web/views/fields/field", ["Field"]),
    # Registry
    "web.core": ("@web/core/registry", ["registry"]),
    "web.Registry": ("@web/core/registry", ["registry"]),
    # Services and hooks
    "web.rpc": ("@web/core/utils/hooks", ["useService"]),
    "web.ajax": ("@web/core/utils/hooks", ["useService"]),
    "web.session": ("@web/session", ["session"]),
    # UI components
    "web.Dialog": ("@web/core/dialog/dialog", ["Dialog"]),
    "web.OwlDialog": ("@web/core/dialog/dialog", ["Dialog"]),
    # Utils
    "web.utils": ("@web/core/browser/browser", ["browser"]),
    "web.mixins": (None, []),  # Removed, hooks replace mixins
    "web.Class": (None, []),  # Removed, native classes replace
    # Specific widgets
    "web.ListController": ("@web/views/list/list_controller", ["ListController"]),
    "web.FormController": ("@web/views/form/form_controller", ["FormController"]),
    "web.BasicController": ("@web/views/basic/basic_controller", ["BasicController"]),
    "web.KanbanController": ("@web/views/kanban/kanban_controller", ["KanbanController"]),
    # Fields
    "web.basic_fields": ("@web/views/fields/basic_fields", ["CharField", "IntegerField"]),
    "web.relational_fields": ("@web/views/fields/relational_fields", ["Many2OneField"]),
    # Misc
    "web.dom_ready": (None, []),  # Not needed in OWL
    "web.time": ("@web/core/l10n/dates", ["formatDate", "parseDate"]),
    "web.framework": ("@web/core/browser/browser", ["browser"]),
    "web.translation": ("@web/core/l10n/translation", ["_t"]),
    "web._t": ("@web/core/l10n/translation", ["_t"]),
}

# Additional service mappings for common patterns
SERVICE_MAPPINGS: dict[str, tuple[str, str]] = {
    # pattern in code → (service_name, hook_import)
    "_rpc": ("orm", "useService"),
    "do_action": ("action", "useService"),
    "notification": ("notification", "useService"),
    "dialog": ("dialog", "useService"),
}


def map_require_to_import(require_path: str) -> tuple[str | None, list[str]]:
    """Map a require() path to its ES import equivalent.

    Returns:
        Tuple of (import_path_or_None, list_of_names_to_import).
        None path means the dependency is removed/not needed.
    """
    if require_path in LEGACY_TO_ES_IMPORTS:
        path, names = LEGACY_TO_ES_IMPORTS[require_path]
        return path, names

    # Try partial match for module-specific imports
    # e.g., 'web.SomeWidget' → try to infer path
    if require_path.startswith("web."):
        # Generic fallback for unknown web.X imports
        return None, []

    # Module-specific requires like 'sale.SaleOrder'
    # These typically become relative imports
    parts = require_path.split(".")
    if len(parts) == 2:
        module, name = parts
        return f"@{module}/{_to_snake_case(name)}", [name]

    return None, []


def get_service_import(pattern: str) -> tuple[str, str] | None:
    """Get the service name and hook for a usage pattern."""
    return SERVICE_MAPPINGS.get(pattern)


def build_import_block(imports: dict[str, set[str]]) -> str:
    """Build a formatted import block from a path→names mapping.

    Args:
        imports: Dict of import_path → set of imported names.

    Returns:
        Formatted ES import statements.
    """
    lines: list[str] = []

    # Sort: @odoo/owl first, then @web/*, then rest
    def sort_key(path: str) -> tuple[int, str]:
        if path.startswith("@odoo/owl"):
            return (0, path)
        if path.startswith("@web/"):
            return (1, path)
        return (2, path)

    for path in sorted(imports.keys(), key=sort_key):
        names = sorted(imports[path])
        if names:
            names_str = ", ".join(names)
            lines.append(f'import {{ {names_str} }} from "{path}";')

    return "\n".join(lines)


def _to_snake_case(name: str) -> str:
    """Convert CamelCase to snake_case."""
    import re
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    s = re.sub(r"([a-z\d])([A-Z])", r"\1_\2", s)
    return s.lower()
