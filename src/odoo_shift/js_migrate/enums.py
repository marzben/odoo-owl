"""Enumerations for the JS migration module."""

from enum import Enum


class JsModulePattern(str, Enum):
    """Pattern type detected in a JavaScript file."""

    ODOO_DEFINE = "odoo_define"
    WIDGET_EXTEND = "widget_extend"
    ABSTRACT_ACTION = "abstract_action"
    OWL_COMPONENT = "owl_component"
    OWL2_COMPONENT = "owl2_component"
    ES_MODULE = "es_module"
    PLAIN_SCRIPT = "plain_script"


class LifecycleMethod(str, Enum):
    """Lifecycle methods found in legacy widgets."""

    INIT = "init"
    WILL_START = "willStart"
    START = "start"
    DESTROY = "destroy"
    RENDER_ELEMENT = "renderElement"
    UPDATE = "update"


class TransformType(str, Enum):
    """Type of file transformation."""

    JS = "js"
    QWEB = "qweb"
    SCSS = "scss"
    MANIFEST = "manifest"


class ConfidenceLevel(str, Enum):
    """Confidence level for transformation results."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    FAILED = "failed"
