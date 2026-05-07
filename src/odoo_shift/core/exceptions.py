"""Custom exceptions for Odoo Shift."""


class ShiftError(Exception):
    """Base exception for all Odoo Shift errors."""


# Backward-compatible alias
OwlError = ShiftError


class DatabaseError(ShiftError):
    """Error connecting to or querying the database."""


class SnapshotError(ShiftError):
    """Error capturing a database snapshot."""


class AnalysisError(ShiftError):
    """Error during schema analysis."""


class PlanningError(ShiftError):
    """Error during migration planning."""


class ExecutionError(ShiftError):
    """Error during migration execution."""


class RollbackError(ExecutionError):
    """Error during rollback (critical - manual intervention may be needed)."""


class ValidationError(ShiftError):
    """Error during validation checks."""


class ConfigError(ShiftError):
    """Error in configuration."""


class VersionError(ShiftError):
    """Unsupported or invalid version."""


class DependencyCycleError(PlanningError):
    """Cycle detected in operation dependency graph."""


class ConflictError(PlanningError):
    """Conflicting operations detected."""


class CheckpointError(ExecutionError):
    """Error with checkpoint system."""
