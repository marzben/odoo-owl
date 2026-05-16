"""Base class for migration scripts."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from odoo_shift.core.enums import OdooVersion
    from .env import MigrationEnv


class BaseMigrationScript:
    """Base class for migration scripts.

    Each script targets a specific module for a specific version hop.
    Override the phase methods to implement custom migration logic.

    Example:
        class AccountScript(BaseMigrationScript):
            module = "account"
            source_version = OdooVersion.V15
            target_version = OdooVersion.V16

            def pre_migrate(self, env: MigrationEnv):
                env.rename_column("account_move", "amount", "amount_total")

            def migrate(self, env: MigrationEnv):
                env.map_values("account_move", "state", {"open": "posted"})

            def post_migrate(self, env: MigrationEnv):
                env.recompute_stored_field(
                    "account.move", "tax_totals",
                    "json_build_object('amount_total', amount_total)"
                )
    """

    module: str = ""
    source_version: "OdooVersion | None" = None
    target_version: "OdooVersion | None" = None

    def pre_migrate(self, env: "MigrationEnv") -> None:
        """Execute before schema migration.

        Use for: renames, data preparation, safety backups.
        """

    def migrate(self, env: "MigrationEnv") -> None:
        """Execute during data migration.

        Use for: data transformations, value mappings, recomputes.
        """

    def post_migrate(self, env: "MigrationEnv") -> None:
        """Execute after data migration.

        Use for: cleanup, constraint re-application, validation.
        """

    def end_migrate(self, env: "MigrationEnv") -> None:
        """Execute at the very end, after all operations.

        Use for: final cleanup, summary logging.
        """

    def __repr__(self) -> str:
        src = self.source_version.value if self.source_version else "?"
        tgt = self.target_version.value if self.target_version else "?"
        return f"<{self.__class__.__name__} module={self.module} {src}->{tgt}>"
