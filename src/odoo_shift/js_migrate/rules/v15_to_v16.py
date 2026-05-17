"""Migration rules from Odoo 15.0 to 16.0 — THE BIG ONE.

This is the major transformation hop: Legacy JS → OWL + Bootstrap 4 → 5.
"""

from __future__ import annotations

from ..transforms.base import BaseTransformRule
from ..transforms.js_transforms import get_all_js_transforms
from ..transforms.qweb_transforms import get_all_qweb_transforms
from ..transforms.scss_transforms import get_all_scss_transforms
from ..transforms.manifest_transforms import get_all_manifest_transforms

from odoo_shift.core.enums import OdooVersion


def get_v15_to_v16_rules() -> list[BaseTransformRule]:
    """Return all rules for the v15 → v16 migration.

    This is the most significant hop, covering:
    - odoo.define → ES modules
    - Widget.extend → OWL Component class
    - Lifecycle methods → setup() hooks
    - this._rpc → orm service
    - this.do_action → action service
    - this.trigger_up → props callbacks
    - this.$el → useRef
    - t-widget → component tags
    - t-raw → t-out
    - widget.X → props.X
    - Bootstrap 4 → 5 classes
    - data-toggle → data-bs-toggle
    - qweb key → assets_backend
    - assets_qweb → assets_backend
    """
    rules: list[BaseTransformRule] = []

    # JS transforms (the core)
    rules.extend(get_all_js_transforms())

    # QWeb transforms
    rules.extend(get_all_qweb_transforms(OdooVersion.V15, OdooVersion.V16))

    # SCSS/CSS transforms (Bootstrap migration)
    rules.extend(get_all_scss_transforms())

    # Manifest transforms
    rules.extend(get_all_manifest_transforms())

    # Sort by priority
    rules.sort(key=lambda r: r.priority)

    return rules
