"""Enumerations used throughout Odoo OWL."""

from enum import Enum, auto


class OdooVersion(str, Enum):
    """Supported Odoo versions."""

    V12 = "12.0"
    V13 = "13.0"
    V14 = "14.0"
    V15 = "15.0"
    V16 = "16.0"
    V17 = "17.0"
    V18 = "18.0"
    V19 = "19.0"

    @property
    def major(self) -> int:
        return int(self.value.split(".")[0])


class ChangeType(str, Enum):
    """Type of schema change detected."""

    ADDED = "added"
    REMOVED = "removed"
    RENAMED = "renamed"
    TYPE_CHANGED = "type_changed"
    MODIFIED = "modified"
    MERGED = "merged"


class FieldTtype(str, Enum):
    """Odoo field types."""

    CHAR = "char"
    TEXT = "text"
    HTML = "html"
    INTEGER = "integer"
    FLOAT = "float"
    MONETARY = "monetary"
    BOOLEAN = "boolean"
    DATE = "date"
    DATETIME = "datetime"
    BINARY = "binary"
    SELECTION = "selection"
    REFERENCE = "reference"
    MANY2ONE = "many2one"
    ONE2MANY = "one2many"
    MANY2MANY = "many2many"
    PROPERTIES = "properties"
    PROPERTIES_DEFINITION = "properties_definition"
    JSON = "json"


class Severity(str, Enum):
    """Severity level for changes and validation issues."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class OperationType(str, Enum):
    """Type of migration operation."""

    RENAME_TABLE = "rename_table"
    RENAME_COLUMN = "rename_column"
    ADD_COLUMN = "add_column"
    DROP_COLUMN = "drop_column"
    ALTER_COLUMN_TYPE = "alter_column_type"
    CREATE_TABLE = "create_table"
    DROP_TABLE = "drop_table"
    ADD_CONSTRAINT = "add_constraint"
    DROP_CONSTRAINT = "drop_constraint"
    CREATE_INDEX = "create_index"
    DROP_INDEX = "drop_index"
    MOVE_DATA = "move_data"
    TRANSFORM_DATA = "transform_data"
    UPDATE_XMLID = "update_xmlid"
    UPDATE_IR_MODEL = "update_ir_model"
    CUSTOM_SQL = "custom_sql"
    MIGRATE_TRANSLATIONS = "migrate_translations"
    VACUUM = "vacuum"

    # Hybrid ORM-level operations
    PYTHON_SCRIPT = "python_script"
    RECOMPUTE_FIELD = "recompute_field"
    UPDATE_SELECTION = "update_selection"
    MIGRATE_VIEW = "migrate_view"
    UPDATE_MENU = "update_menu"
    UPDATE_SECURITY = "update_security"
    RPC_CALL = "rpc_call"


class MigrationPhase(str, Enum):
    """Phases of the migration process."""

    PRE_VALIDATION = "pre_validation"
    SCHEMA_MIGRATION = "schema_migration"
    DATA_MIGRATION = "data_migration"
    POST_MIGRATION = "post_migration"
    POST_VALIDATION = "post_validation"


class ExecutionMode(str, Enum):
    """How to execute the migration."""

    LIVE = "live"
    DRY_RUN = "dry_run"
    EXPLAIN = "explain"


class ExecutionStatus(str, Enum):
    """Status of a migration execution."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"
    PARTIAL = "partial"


class OperationStatus(str, Enum):
    """Status of a single operation execution."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    ROLLED_BACK = "rolled_back"


class ValidationPhase(str, Enum):
    """When to run validation checks."""

    PRE = "pre"
    POST = "post"


class CheckStatus(str, Enum):
    """Result of a validation check."""

    PASSED = "passed"
    WARNING = "warning"
    FAILED = "failed"
    SKIPPED = "skipped"


class MatchConfidence(str, Enum):
    """Confidence level for heuristic matches."""

    EXACT = "exact"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"
