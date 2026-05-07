"""Version handler for Odoo 13.0 -> 14.0 migration."""

from odoo_shift.core.enums import OdooVersion
from odoo_shift.versioning.base import BaseVersionHandler


class V13ToV14Handler(BaseVersionHandler):

    @property
    def source_version(self) -> OdooVersion:
        return OdooVersion.V13

    @property
    def target_version(self) -> OdooVersion:
        return OdooVersion.V14

    def known_model_renames(self) -> dict[str, str]:
        return {
            "mail.followers": "mail.followers",  # structure changed
            "account.bank.statement.line": "account.bank.statement.line",
        }

    def known_field_renames(self) -> dict[str, dict[str, str]]:
        return {
            "res.partner": {
                "image": "image_1920",
                "image_medium": "image_128",
                "image_small": "image_128",
            },
            "product.template": {
                "image": "image_1920",
                "image_medium": "image_128",
                "image_small": "image_128",
            },
        }
