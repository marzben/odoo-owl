"""Odoo field type to PostgreSQL type mapping."""

from __future__ import annotations

# Mapping from Odoo ttype -> expected PostgreSQL column type
TTYPE_TO_PG: dict[str, str] = {
    "char": "character varying",
    "text": "text",
    "html": "text",
    "integer": "integer",
    "float": "double precision",
    "monetary": "numeric",
    "boolean": "boolean",
    "date": "date",
    "datetime": "timestamp without time zone",
    "binary": "bytea",
    "selection": "character varying",
    "reference": "character varying",
    "many2one": "integer",
    "serialized": "text",
    "properties": "jsonb",
    "properties_definition": "jsonb",
    "json": "jsonb",
}

# Types that are compatible (can be cast without data loss)
COMPATIBLE_PG_TYPES: dict[str, set[str]] = {
    "integer": {"bigint", "numeric", "double precision"},
    "character varying": {"text"},
    "text": {"character varying"},
    "numeric": {"double precision"},
    "double precision": {"numeric"},
    "boolean": {"integer", "smallint"},
    "timestamp without time zone": {"timestamp with time zone"},
    "timestamp with time zone": {"timestamp without time zone"},
}


def pg_type_for_ttype(ttype: str) -> str | None:
    """Get the expected PostgreSQL type for an Odoo field type."""
    return TTYPE_TO_PG.get(ttype)


def are_pg_types_compatible(old_type: str, new_type: str) -> bool:
    """Check if two PostgreSQL types are compatible for implicit casting."""
    if old_type == new_type:
        return True
    return new_type in COMPATIBLE_PG_TYPES.get(old_type, set())


def is_relational_ttype(ttype: str) -> bool:
    """Check if a field type is relational."""
    return ttype in {"many2one", "one2many", "many2many"}


def needs_column(ttype: str) -> bool:
    """Check if a field type needs a physical column in the database."""
    return ttype not in {"one2many", "many2many"}
