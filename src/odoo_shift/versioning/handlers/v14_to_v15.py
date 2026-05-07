"""Version handler for Odoo 14.0 -> 15.0 migration."""

from odoo_shift.core.enums import OdooVersion
from odoo_shift.versioning.base import BaseVersionHandler


class V14ToV15Handler(BaseVersionHandler):

    @property
    def source_version(self) -> OdooVersion:
        return OdooVersion.V14

    @property
    def target_version(self) -> OdooVersion:
        return OdooVersion.V15

    def known_model_renames(self) -> dict[str, str]:
        return {
            "mail.activity.mixin": "mail.activity.mixin",
            "website.published.mixin": "website.published.mixin",
        }

    def known_field_renames(self) -> dict[str, dict[str, str]]:
        return {
            "account.move": {
                "invoice_payment_ref": "payment_reference",
                "invoice_sent": "is_move_sent",
            },
            "account.move.line": {
                "tag_ids": "tax_tag_ids",
            },
            "sale.order": {
                "confirmation_date": "date_order",
            },
        }
