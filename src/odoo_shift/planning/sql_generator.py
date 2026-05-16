"""SQL generation for migration operations."""

from __future__ import annotations

from odoo_shift.utils.naming import model_to_table


def _escape_literal(value: str) -> str:
    """Escape a string literal for safe inclusion in SQL (prevent injection)."""
    return value.replace("'", "''")


def sql_rename_table(old_table: str, new_table: str) -> str:
    return f'ALTER TABLE "{old_table}" RENAME TO "{new_table}";'


def sql_rename_table_rollback(old_table: str, new_table: str) -> str:
    return f'ALTER TABLE "{new_table}" RENAME TO "{old_table}";'


def sql_rename_column(table: str, old_col: str, new_col: str) -> str:
    return f'ALTER TABLE "{table}" RENAME COLUMN "{old_col}" TO "{new_col}";'


def sql_rename_column_rollback(table: str, old_col: str, new_col: str) -> str:
    return f'ALTER TABLE "{table}" RENAME COLUMN "{new_col}" TO "{old_col}";'


def _if_table_exists(table: str, stmt: str) -> str:
    """Wrap a statement so it only runs if the table exists."""
    safe_table = _escape_literal(table)
    safe_stmt = stmt.replace("'", "''")
    return (
        f"DO $$ BEGIN IF EXISTS "
        f"(SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = '{safe_table}') "
        f"THEN EXECUTE '{safe_stmt}'; END IF; END $$;"
    )


def sql_add_column(
    table: str,
    column: str,
    pg_type: str,
    nullable: bool = True,
    default: str | None = None,
) -> str:
    null = "" if nullable else " NOT NULL"
    dflt = f" DEFAULT {default}" if default else ""
    stmt = f'ALTER TABLE "{table}" ADD COLUMN IF NOT EXISTS "{column}" {pg_type}{null}{dflt}'
    return _if_table_exists(table, stmt)


def sql_drop_column(table: str, column: str) -> str:
    stmt = f'ALTER TABLE "{table}" DROP COLUMN IF EXISTS "{column}"'
    return _if_table_exists(table, stmt)


def sql_alter_column_type(
    table: str, column: str, new_type: str, using: str | None = None
) -> str:
    using_clause = f" USING {using}" if using else ""
    stmt = f'ALTER TABLE "{table}" ALTER COLUMN "{column}" TYPE {new_type}{using_clause}'
    return _if_table_exists(table, stmt)


def sql_create_table(table: str, columns: list[tuple[str, str]]) -> str:
    """Generate CREATE TABLE with given columns as (name, type) pairs."""
    col_defs = ", ".join(f'"{name}" {typ}' for name, typ in columns)
    return f'CREATE TABLE IF NOT EXISTS "{table}" (id SERIAL PRIMARY KEY, {col_defs});'


def sql_drop_table(table: str) -> str:
    return f'DROP TABLE IF EXISTS "{table}" CASCADE;'


def sql_add_constraint_fk(
    table: str,
    constraint_name: str,
    column: str,
    foreign_table: str,
    foreign_column: str = "id",
) -> str:
    return (
        f'ALTER TABLE "{table}" ADD CONSTRAINT "{constraint_name}" '
        f'FOREIGN KEY ("{column}") REFERENCES "{foreign_table}" ("{foreign_column}");'
    )


def sql_drop_constraint(table: str, constraint_name: str) -> str:
    return f'ALTER TABLE "{table}" DROP CONSTRAINT IF EXISTS "{constraint_name}";'


def sql_create_index(
    index_name: str, table: str, columns: list[str], unique: bool = False
) -> str:
    unique_str = "UNIQUE " if unique else ""
    cols = ", ".join(f'"{c}"' for c in columns)
    return f'CREATE {unique_str}INDEX IF NOT EXISTS "{index_name}" ON "{table}" ({cols});'


def sql_drop_index(index_name: str) -> str:
    return f'DROP INDEX IF EXISTS "{index_name}";'


def sql_move_data(
    source_table: str,
    target_table: str,
    column_mapping: dict[str, str],
    on_conflict: str | None = None,
) -> str:
    """Generate INSERT INTO ... SELECT for data migration.

    Args:
        on_conflict: Optional ON CONFLICT clause (e.g. "DO NOTHING" or
                     "DO UPDATE SET name = EXCLUDED.name").
    """
    src_cols = ", ".join(f'"{c}"' for c in column_mapping.keys())
    tgt_cols = ", ".join(f'"{c}"' for c in column_mapping.values())
    stmt = (
        f'INSERT INTO "{target_table}" ({tgt_cols}) '
        f'SELECT {src_cols} FROM "{source_table}"'
    )
    if on_conflict:
        stmt += f" ON CONFLICT {on_conflict}"
    return stmt + ";"


def sql_update_xmlids(old_model: str, new_model: str) -> str:
    """Update ir_model_data references after a model rename."""
    old = _escape_literal(old_model)
    new = _escape_literal(new_model)
    return f"UPDATE ir_model_data SET model = '{new}' WHERE model = '{old}';"


def sql_update_ir_model(old_model: str, new_model: str) -> str:
    """Update ir_model and ir_model_fields after a model rename."""
    old = _escape_literal(old_model)
    new = _escape_literal(new_model)
    return (
        f"UPDATE ir_model SET model = '{new}' WHERE model = '{old}';\n"
        f"UPDATE ir_model_fields SET model = '{new}' WHERE model = '{old}';\n"
        f"UPDATE ir_model_fields SET relation = '{new}' WHERE relation = '{old}';"
    )


def sql_vacuum(table: str) -> str:
    return f'VACUUM ANALYZE "{table}";'
