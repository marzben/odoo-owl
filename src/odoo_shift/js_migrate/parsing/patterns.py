"""Regex patterns for detecting Odoo JavaScript constructs."""

import re

# Module definition patterns
ODOO_DEFINE = re.compile(
    r"""odoo\s*\.\s*define\s*\(\s*['"]([^'"]+)['"]\s*,\s*(?:\[([^\]]*)\]\s*,\s*)?function\s*\(([^)]*)\)""",
    re.DOTALL,
)

# ES module marker
ODOO_MODULE_TAG = re.compile(r"/\*\*\s*@odoo-module\s*\*\*/")

# require() calls
REQUIRE_CALL = re.compile(
    r"""(?:var|let|const)\s+(\w+)\s*=\s*require\s*\(\s*['"]([^'"]+)['"]\s*\)"""
)

# Widget.extend / AbstractAction.extend patterns
WIDGET_EXTEND = re.compile(
    r"""(?:var|let|const)\s+(\w+)\s*=\s*(\w+)\s*\.\s*extend\s*\(\s*\{""",
    re.DOTALL,
)

# Class-name detection from return statement
RETURN_WIDGET = re.compile(r"""return\s+(\w+)\s*;?\s*\}""")

# Events hash: events: { 'click .btn': '_onClick', ... }
EVENTS_HASH = re.compile(
    r"""events\s*:\s*(?:_\.extend\s*\(\s*\{\s*\}\s*,\s*[^,]+\s*,\s*)?\{([^}]*)\}""",
    re.DOTALL,
)

# Custom events hash
CUSTOM_EVENTS_HASH = re.compile(
    r"""custom_events\s*:\s*\{([^}]*)\}""",
    re.DOTALL,
)

# Template name: template: 'module.TemplateName'
TEMPLATE_NAME = re.compile(
    r"""template\s*:\s*['"]([^'"]+)['"]"""
)

# Lifecycle methods
LIFECYCLE_INIT = re.compile(r"""init\s*:\s*function\s*\([^)]*\)\s*\{""")
LIFECYCLE_WILL_START = re.compile(r"""willStart\s*:\s*function\s*\([^)]*\)\s*\{""")
LIFECYCLE_START = re.compile(r"""start\s*:\s*function\s*\([^)]*\)\s*\{""")
LIFECYCLE_DESTROY = re.compile(r"""destroy\s*:\s*function\s*\([^)]*\)\s*\{""")
LIFECYCLE_RENDER_ELEMENT = re.compile(r"""renderElement\s*:\s*function\s*\([^)]*\)\s*\{""")

# RPC calls
RPC_CALL = re.compile(r"""this\s*\.\s*_rpc\s*\(""")

# do_action calls
DO_ACTION = re.compile(r"""this\s*\.\s*do_action\s*\(""")

# trigger_up calls
TRIGGER_UP = re.compile(r"""this\s*\.\s*trigger_up\s*\(""")

# $el usage
JQUERY_EL = re.compile(r"""this\s*\.\s*\$(?:el)?\s*[\.(]""")

# Event string parsing: 'event selector': 'handler'
EVENT_ENTRY = re.compile(
    r"""['"]([^'"]+)['"]\s*:\s*['"]([^'"]+)['"]"""
)

# Method definition: methodName: function(...) {
METHOD_DEF = re.compile(
    r"""(\w+)\s*:\s*function\s*\(([^)]*)\)\s*\{""",
    re.DOTALL,
)

# Import from ES module
ES_IMPORT = re.compile(
    r"""import\s+\{([^}]+)\}\s+from\s+['"]([^'"]+)['"]"""
)

# OWL Component class
OWL_CLASS = re.compile(
    r"""class\s+(\w+)\s+extends\s+(\w+)"""
)

# Registry add
REGISTRY_ADD = re.compile(
    r"""registry\s*\.\s*category\s*\(\s*['"]([^'"]+)['"]\s*\)\s*\.\s*add\s*\("""
)

# Known base classes that map to Widget
WIDGET_BASE_CLASSES = frozenset({
    "Widget", "AbstractAction", "AbstractField",
    "AbstractController", "FormController", "ListController",
    "BasicView", "AbstractView", "View",
})
