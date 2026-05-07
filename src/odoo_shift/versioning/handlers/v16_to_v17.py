"""Version handler for Odoo 16.0 -> 17.0 migration."""

from odoo_shift.core.enums import OdooVersion
from odoo_shift.versioning.base import BaseVersionHandler


class V16ToV17Handler(BaseVersionHandler):

    @property
    def source_version(self) -> OdooVersion:
        return OdooVersion.V16

    @property
    def target_version(self) -> OdooVersion:
        return OdooVersion.V17

    def known_model_renames(self) -> dict[str, str]:
        return {
            "payment.acquirer": "payment.provider",
            "payment.icon": "payment.icon",
        }

    def known_field_renames(self) -> dict[str, dict[str, str]]:
        return {
            "payment.provider": {
                "acquirer_reference": "provider_reference",
                "acquirer_id": "provider_id",
            },
            "payment.transaction": {
                "acquirer_id": "provider_id",
                "acquirer_reference": "provider_reference",
            },
            "payment.token": {
                "acquirer_id": "provider_id",
                "acquirer_ref": "provider_ref",
            },
            "account.move": {
                "edi_state": "edi_state",
            },
        }
