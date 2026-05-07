"""Version handler for Odoo 12.0 -> 13.0 migration."""

from odoo_shift.core.enums import OdooVersion
from odoo_shift.versioning.base import BaseVersionHandler


class V12ToV13Handler(BaseVersionHandler):

    @property
    def source_version(self) -> OdooVersion:
        return OdooVersion.V12

    @property
    def target_version(self) -> OdooVersion:
        return OdooVersion.V13

    def known_model_renames(self) -> dict[str, str]:
        return {
            "account.register.payments": "account.payment.register",
            "mail.mail.statistics": "mailing.trace",
            "mass.mailing.contact": "mailing.contact",
            "mass.mailing.list": "mailing.list",
            "mass.mailing": "mailing.mailing",
            "mass.mailing.campaign": "mailing.campaign",
            "mass.mailing.stats.link": "link.tracker",
        }

    def known_field_renames(self) -> dict[str, dict[str, str]]:
        return {
            "account.move": {
                "number": "name",
            },
            "product.template": {
                "weight_uom_id": "weight_uom_name",
            },
        }
