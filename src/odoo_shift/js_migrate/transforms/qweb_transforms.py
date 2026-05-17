"""QWeb template transformation rules."""

from __future__ import annotations

import re

from odoo_shift.core.enums import OdooVersion

from .base import BaseTransformRule


class TWidgetToComponent(BaseTransformRule):
    """Transform t-widget directives to component tags."""

    name = "t_widget_to_component"
    description = "Convert <t t-widget='X'/> to <X/>"
    priority = 20
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        return "t-widget=" in content

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        # <t t-widget="WidgetName" t-props="..."/>
        def replace_widget(m: re.Match) -> str:
            widget_name = m.group(1)
            rest = m.group(2) or ""
            # Remove t-props and convert to direct props
            rest = re.sub(r'\s*t-props="[^"]*"', "", rest)
            return f"<{widget_name}{rest}/>"

        content = re.sub(
            r"""<t\s+t-widget=["']([^"']+)["']([^/]*)/\s*>""",
            replace_widget,
            content,
        )

        # Handle non-self-closing: <t t-widget="X">...</t>
        def replace_widget_block(m: re.Match) -> str:
            widget_name = m.group(1)
            attrs = m.group(2) or ""
            inner = m.group(3) or ""
            attrs = re.sub(r'\s*t-widget="[^"]*"', "", attrs)
            return f"<{widget_name}{attrs}>{inner}</{widget_name}>"

        content = re.sub(
            r"""<t\s+t-widget=["']([^"']+)["']([^>]*)>(.*?)</t>""",
            replace_widget_block,
            content,
            flags=re.DOTALL,
        )

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.15


class TRawToTOut(BaseTransformRule):
    """Transform t-raw to t-out."""

    name = "t_raw_to_t_out"
    description = "Convert t-raw to t-out (with markup() for safe HTML)"
    priority = 30
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        return "t-raw=" in content

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        content = content.replace("t-raw=", "t-out=")
        warnings.append(
            "t-raw converted to t-out. Use markup() in JS for trusted HTML content."
        )

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.1


class WidgetPropertyToProps(BaseTransformRule):
    """Transform widget.property references to props/state."""

    name = "widget_property_to_props"
    description = "Convert widget.X references to props.X or state.X"
    priority = 40
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        return "widget." in content

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        # In QWeb templates, widget.X becomes props.X
        content = re.sub(r"\bwidget\.(\w+)", r"props.\1", content)

        warnings.append(
            "widget.X converted to props.X. Review if some should be state.X instead."
        )

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.1


class AddTKeyToForEach(BaseTransformRule):
    """Add t-key to t-foreach loops that lack one."""

    name = "add_t_key_to_foreach"
    description = "Add required t-key attribute to t-foreach loops"
    priority = 50
    source_version = OdooVersion.V15
    target_version = OdooVersion.V16

    def applies_to(self, content: str) -> bool:
        # Has t-foreach but missing t-key on same element
        if "t-foreach=" not in content:
            return False
        # Check if any t-foreach lacks a t-key
        foreach_elements = re.findall(r"<[^>]*t-foreach=[^>]*>", content)
        for elem in foreach_elements:
            if "t-key=" not in elem:
                return True
        return False

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []

        def add_key(m: re.Match) -> str:
            tag = m.group(0)
            if "t-key=" in tag:
                return tag
            # Extract the t-as variable name for the key
            as_match = re.search(r't-as="([^"]+)"', tag)
            if as_match:
                as_var = as_match.group(1)
                # Insert t-key before the closing >
                key_attr = f' t-key="{as_var}_index"'
            else:
                key_attr = ' t-key="__id"'
            # Insert before closing > or />
            if tag.endswith("/>"):
                return tag[:-2] + key_attr + "/>"
            return tag[:-1] + key_attr + ">"

        content = re.sub(r"<[^>]*t-foreach=[^>]*>", add_key, content)
        warnings.append("Added t-key to t-foreach loops. Review key values.")

        return content, warnings

    @property
    def confidence_contribution(self) -> float:
        return 0.05


class TSetSlotMigration(BaseTransformRule):
    """Transform t-set slot patterns for OWL 2 (v17+)."""

    name = "t_set_to_t_set_slot"
    description = "Convert t-set slot patterns to t-set-slot (OWL 2)"
    priority = 30
    source_version = OdooVersion.V16
    target_version = OdooVersion.V17

    def applies_to(self, content: str) -> bool:
        # Look for t-set used as slot definition pattern
        return bool(re.search(r't-set="[^"]*"\s+t-value=', content))

    def apply(self, content: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        warnings.append(
            "t-set to t-set-slot migration is context-dependent. Review manually."
        )
        return content, warnings


def get_all_qweb_transforms(
    source_version: OdooVersion = OdooVersion.V15,
    target_version: OdooVersion = OdooVersion.V16,
) -> list[BaseTransformRule]:
    """Return applicable QWeb transform rules for the version hop."""
    all_rules = [
        TWidgetToComponent(),
        TRawToTOut(),
        WidgetPropertyToProps(),
        AddTKeyToForEach(),
        TSetSlotMigration(),
    ]
    return [
        r
        for r in all_rules
        if r.source_version.major >= source_version.major
        and r.target_version.major <= target_version.major
    ]
