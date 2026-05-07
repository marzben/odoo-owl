"""Version handler for Odoo 17.0 -> 18.0 migration."""

from odoo_shift.core.enums import OdooVersion
from odoo_shift.versioning.base import BaseVersionHandler


class V17ToV18Handler(BaseVersionHandler):

    @property
    def source_version(self) -> OdooVersion:
        return OdooVersion.V17

    @property
    def target_version(self) -> OdooVersion:
        return OdooVersion.V18

    def known_model_renames(self) -> dict[str, str]:
        return {
            "mrp.workcenter.productivity": "mrp.workcenter.productivity",
            "loyalty.program": "loyalty.program",
        }

    def known_field_renames(self) -> dict[str, dict[str, str]]:
        return {
            "res.partner": {
                "child_ids": "child_ids",
            },
            "sale.order": {
                "amount_undiscounted": "amount_undiscounted",
            },
        }
