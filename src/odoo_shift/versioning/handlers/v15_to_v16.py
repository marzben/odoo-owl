"""Version handler for Odoo 15.0 -> 16.0 migration.

Major change: Translation system migration from ir.translation to JSONB columns.
"""

from odoo_shift.core.enums import (
    MigrationPhase,
    OdooVersion,
    OperationType,
    Severity,
)
from odoo_shift.core.models import MigrationOperation
from odoo_shift.versioning.base import BaseVersionHandler


class V15ToV16Handler(BaseVersionHandler):

    @property
    def source_version(self) -> OdooVersion:
        return OdooVersion.V15

    @property
    def target_version(self) -> OdooVersion:
        return OdooVersion.V16

    def known_model_renames(self) -> dict[str, str]:
        return {
            "payment.acquirer": "payment.provider",
            "payment.acquirer.onboarding.wizard": "payment.provider.onboarding.wizard",
            "sale.payment.acquirer.onboarding.wizard": "sale.payment.provider.onboarding.wizard",
            "stock.production.lot": "stock.lot",
            "stock.location.route": "stock.route",
            "mail.channel.partner": "mail.channel.member",
            "account.tax.carryover.line": "account.report.external.value",
            "account.analytic.tag": "account.analytic.plan",
            "mail.resend.cancel": "mail.message.schedule",
            "account.analytic.distribution": "account.analytic.distribution.model",
            "snailmail.letter.cancel": "mail.template.reset",
            "sms.cancel": "sms.template.reset",
        }

    def known_field_renames(self) -> dict[str, dict[str, str]]:
        return {
            "sale.order": {
                "note": "narration",
            },
            "stock.move.line": {
                "product_uom_qty": "reserved_uom_qty",
                "product_qty": "reserved_qty",
            },
            "payment.provider": {
                "acquirer_reference": "provider_reference",
            },
        }

    def data_operations(self) -> list[MigrationOperation]:
        """Translation system migration: ir.translation -> JSONB columns.

        Strategy:
        1. For each translatable field, build a JSONB object with all translations.
        2. Always include 'en_US' key with the original column value as fallback.
        3. Merge with any translations found in ir_translation.
        4. ALTER COLUMN type to JSONB.
        """
        return [
            MigrationOperation(
                id="v15v16_translations_001",
                type=OperationType.MIGRATE_TRANSLATIONS,
                phase=MigrationPhase.DATA_MIGRATION,
                description=(
                    "Migrate translations from ir_translation table to JSONB columns. "
                    "For each translatable field, convert the original value to "
                    "{'en_US': value} and merge with ir_translation entries."
                ),
                severity=Severity.CRITICAL,
                sql="""
DO $$
DECLARE
    rec RECORD;
    tbl TEXT;
    col TEXT;
    col_type TEXT;
    fields_to_migrate TEXT[][];
    i INT;
    field_model TEXT;
    field_name TEXT;
    field_table TEXT;
BEGIN
    -- Collect all translatable fields FIRST (avoid cursor conflict with ALTER TABLE)
    CREATE TEMP TABLE _owl_translate_fields AS
        SELECT f.model, f.name AS field_name,
               replace(f.model, '.', '_') AS table_name
        FROM ir_model_fields f
        WHERE f.translate = true AND f.store = true
          AND f.ttype IN ('char', 'text', 'html');

    FOR rec IN SELECT * FROM _owl_translate_fields
    LOOP
        tbl := rec.table_name;
        col := rec.field_name;

        -- Check if table and column exist
        SELECT c.data_type INTO col_type
        FROM information_schema.columns c
        WHERE c.table_schema = 'public'
          AND c.table_name = tbl AND c.column_name = col;

        IF col_type IS NULL THEN
            CONTINUE;
        END IF;

        -- Skip if already jsonb
        IF col_type = 'jsonb' THEN
            CONTINUE;
        END IF;

        -- Step 1: Add temp JSONB column
        EXECUTE format(
            'ALTER TABLE %I ADD COLUMN %I jsonb',
            tbl, col || '__jsonb'
        );

        -- Step 2: Fill with {'en_US': original} merged with translations
        EXECUTE format(
            'UPDATE %I SET %I = COALESCE(
                (SELECT jsonb_object_agg(t.lang, t.value)
                 FROM ir_translation t
                 WHERE t.type = ''model''
                   AND t.name = %L || '','' || %L
                   AND t.res_id = %I.id
                   AND t.value IS NOT NULL
                   AND t.value != ''''
                ), ''{}''::jsonb
            ) || jsonb_build_object(''en_US'', %I::text)
            WHERE %I IS NOT NULL',
            tbl, col || '__jsonb',
            rec.model, rec.field_name,
            tbl, col, col
        );

        -- Step 3: Drop old column, rename temp
        EXECUTE format('ALTER TABLE %I DROP COLUMN %I', tbl, col);
        EXECUTE format('ALTER TABLE %I RENAME COLUMN %I TO %I', tbl, col || '__jsonb', col);
    END LOOP;

    DROP TABLE IF EXISTS _owl_translate_fields;
END $$;
""",
                rollback_sql="-- Cannot reverse JSONB translation migration automatically",
                destructive=True,
                requires_confirmation=True,
            ),
        ]
