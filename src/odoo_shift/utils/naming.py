"""Odoo naming conventions and utilities."""

from __future__ import annotations

import re


# Odoo historical table name exceptions (model -> actual table name)
_TABLE_NAME_OVERRIDES: dict[str, str] = {
    "ir.actions.actions": "ir_actions",
    "ir.actions.act_window": "ir_act_window",
    "ir.actions.act_window_close": "ir_act_window_close",
    "ir.actions.act_window.view": "ir_act_window_view",
    "ir.actions.act_url": "ir_act_url",
    "ir.actions.server": "ir_act_server",
    "ir.actions.client": "ir_act_client",
    "ir.actions.report": "ir_act_report_xml",
    "ir.actions.report.xml": "ir_act_report_xml",
    "stock.picking.type": "stock_picking_type",
    "mail.mail": "mail_mail",
}


def model_to_table(model_name: str) -> str:
    """Convert an Odoo model name to its default PostgreSQL table name.

    Handles Odoo's historical exceptions where table names don't
    follow the simple dot-to-underscore rule.

    Example: 'res.partner' -> 'res_partner'
    Example: 'ir.actions.server' -> 'ir_act_server'
    """
    if model_name in _TABLE_NAME_OVERRIDES:
        return _TABLE_NAME_OVERRIDES[model_name]
    return model_name.replace(".", "_")


def table_to_model(table_name: str) -> str:
    """Guess an Odoo model name from a table name (best effort).

    Example: 'res_partner' -> 'res.partner'
    """
    return table_name.replace("_", ".")


def field_to_column(field_name: str) -> str:
    """Convert an Odoo field name to its default column name.

    Most fields use the same name. Many2one fields add '_id' suffix
    if not already present (but we don't enforce that here).
    """
    return field_name


def is_magic_column(name: str) -> bool:
    """Check if a column is one of Odoo's automatic/magic columns."""
    return name in {
        "id",
        "create_uid",
        "create_date",
        "write_uid",
        "write_date",
        "__last_update",
    }


def normalize_model_name(name: str) -> str:
    """Normalize a model name for comparison."""
    return name.strip().lower()


def normalize_field_name(name: str) -> str:
    """Normalize a field name for comparison."""
    return name.strip().lower()


def extract_module_from_xmlid(xmlid: str) -> str:
    """Extract the module part from a fully-qualified XML ID.

    Example: 'base.res_partner' -> 'base'
    """
    parts = xmlid.split(".", 1)
    return parts[0] if len(parts) == 2 else ""


def extract_name_from_xmlid(xmlid: str) -> str:
    """Extract the name part from a fully-qualified XML ID.

    Example: 'base.res_partner' -> 'res_partner'
    """
    parts = xmlid.split(".", 1)
    return parts[1] if len(parts) == 2 else xmlid


# _CAMEL_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_CAMEL_RE = re.compile(r'(?<!^)(?=[A-Z])')


def camel_to_snake(name: str) -> str:
    """Convert CamelCase to snake_case."""
    return _CAMEL_RE.sub("_", name).lower()
