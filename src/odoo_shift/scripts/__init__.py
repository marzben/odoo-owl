"""Migration script system for Odoo Shift.

Provides a plugin-based architecture for custom migration scripts
that can execute alongside auto-generated SQL operations.
"""

from .base_script import BaseMigrationScript
from .env import MigrationEnv
from .registry import ScriptRegistry

__all__ = ["BaseMigrationScript", "MigrationEnv", "ScriptRegistry"]
