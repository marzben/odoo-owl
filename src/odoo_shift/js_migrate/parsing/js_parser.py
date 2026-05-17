"""JavaScript parser: combines regex patterns + ast_lite to produce JsFileInfo."""

from __future__ import annotations

from ..enums import JsModulePattern, LifecycleMethod
from ..models import JsFileInfo
from . import patterns
from .ast_lite import find_method_body


def parse_js_file(path: str, content: str) -> JsFileInfo:
    """Parse a JavaScript file and extract structural information.

    Uses regex pattern matching and lightweight brace-matching to detect
    the Odoo-specific patterns (odoo.define, Widget.extend, etc.) and
    extract lifecycle methods, events, dependencies, etc.
    """
    info = JsFileInfo(path=path, raw_content=content)

    # Detect if it's already an ES module
    if patterns.ODOO_MODULE_TAG.search(content):
        info.pattern = JsModulePattern.ES_MODULE
        _parse_es_module(info, content)
        return info

    # Detect OWL class
    owl_match = patterns.OWL_CLASS.search(content)
    if owl_match and not patterns.ODOO_DEFINE.search(content):
        info.pattern = JsModulePattern.OWL_COMPONENT
        info.class_name = owl_match.group(1)
        info.parent_class = owl_match.group(2)
        return info

    # Try odoo.define
    define_match = patterns.ODOO_DEFINE.search(content)
    if define_match:
        info.module_name = define_match.group(1)
        _parse_require_calls(info, content)
        _parse_widget_extend(info, content)
        _parse_events(info, content)
        _parse_lifecycle(info, content)
        _parse_template(info, content)
        _parse_rpc_usage(info, content)
        _parse_method_bodies(info, content)
    else:
        info.pattern = JsModulePattern.PLAIN_SCRIPT

    return info


def _parse_es_module(info: JsFileInfo, content: str) -> None:
    """Parse an existing ES module file."""
    # Extract imports
    for match in patterns.ES_IMPORT.finditer(content):
        info.dependencies.append(match.group(2))

    # Detect OWL class
    owl_match = patterns.OWL_CLASS.search(content)
    if owl_match:
        info.class_name = owl_match.group(1)
        info.parent_class = owl_match.group(2)
        if "Component" in info.parent_class:
            info.pattern = JsModulePattern.OWL_COMPONENT


def _parse_require_calls(info: JsFileInfo, content: str) -> None:
    """Extract require() dependencies."""
    for match in patterns.REQUIRE_CALL.finditer(content):
        dep_module = match.group(2)
        info.dependencies.append(dep_module)


def _parse_widget_extend(info: JsFileInfo, content: str) -> None:
    """Detect Widget.extend or AbstractAction.extend patterns."""
    match = patterns.WIDGET_EXTEND.search(content)
    if match:
        info.class_name = match.group(1)
        info.parent_class = match.group(2)

        if info.parent_class == "AbstractAction":
            info.pattern = JsModulePattern.ABSTRACT_ACTION
        elif info.parent_class in patterns.WIDGET_BASE_CLASSES:
            info.pattern = JsModulePattern.WIDGET_EXTEND
        else:
            info.pattern = JsModulePattern.ODOO_DEFINE
    else:
        info.pattern = JsModulePattern.ODOO_DEFINE


def _parse_events(info: JsFileInfo, content: str) -> None:
    """Extract events and custom_events hashes."""
    events_match = patterns.EVENTS_HASH.search(content)
    if events_match:
        events_body = events_match.group(1)
        for entry in patterns.EVENT_ENTRY.finditer(events_body):
            info.events_hash[entry.group(1)] = entry.group(2)

    custom_match = patterns.CUSTOM_EVENTS_HASH.search(content)
    if custom_match:
        custom_body = custom_match.group(1)
        for entry in patterns.EVENT_ENTRY.finditer(custom_body):
            info.custom_events[entry.group(1)] = entry.group(2)


def _parse_lifecycle(info: JsFileInfo, content: str) -> None:
    """Detect lifecycle methods."""
    if patterns.LIFECYCLE_INIT.search(content):
        info.lifecycle_methods.append(LifecycleMethod.INIT)
    if patterns.LIFECYCLE_WILL_START.search(content):
        info.lifecycle_methods.append(LifecycleMethod.WILL_START)
    if patterns.LIFECYCLE_START.search(content):
        info.lifecycle_methods.append(LifecycleMethod.START)
    if patterns.LIFECYCLE_DESTROY.search(content):
        info.lifecycle_methods.append(LifecycleMethod.DESTROY)
    if patterns.LIFECYCLE_RENDER_ELEMENT.search(content):
        info.lifecycle_methods.append(LifecycleMethod.RENDER_ELEMENT)


def _parse_template(info: JsFileInfo, content: str) -> None:
    """Extract template name."""
    match = patterns.TEMPLATE_NAME.search(content)
    if match:
        info.template_name = match.group(1)


def _parse_rpc_usage(info: JsFileInfo, content: str) -> None:
    """Detect RPC and action usage."""
    info.has_rpc_calls = bool(patterns.RPC_CALL.search(content))
    info.uses_do_action = bool(patterns.DO_ACTION.search(content))


def _parse_method_bodies(info: JsFileInfo, content: str) -> None:
    """Extract bodies of key methods for transformation."""
    for method_name in ("init", "willStart", "start", "destroy"):
        body = find_method_body(content, method_name)
        if body:
            info.method_bodies[method_name] = body.strip()
