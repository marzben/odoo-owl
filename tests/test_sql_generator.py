"""Tests for SQL generation."""

from odoo_shift.planning.sql_generator import (
    _escape_literal,
    sql_add_column,
    sql_alter_column_type,
    sql_create_index,
    sql_create_table,
    sql_drop_column,
    sql_drop_constraint,
    sql_drop_index,
    sql_drop_table,
    sql_move_data,
    sql_rename_column,
    sql_rename_column_rollback,
    sql_rename_table,
    sql_rename_table_rollback,
    sql_update_ir_model,
    sql_update_xmlids,
    sql_vacuum,
)


class TestSQLGenerator:
    def test_rename_table(self):
        sql = sql_rename_table("old_table", "new_table")
        assert 'ALTER TABLE "old_table" RENAME TO "new_table"' in sql

    def test_rename_table_rollback(self):
        sql = sql_rename_table_rollback("old_table", "new_table")
        assert 'ALTER TABLE "new_table" RENAME TO "old_table"' in sql

    def test_rename_column(self):
        sql = sql_rename_column("my_table", "old_col", "new_col")
        assert '"my_table"' in sql
        assert '"old_col"' in sql
        assert '"new_col"' in sql

    def test_rename_column_rollback(self):
        sql = sql_rename_column_rollback("my_table", "old_col", "new_col")
        assert '"new_col"' in sql
        assert '"old_col"' in sql

    def test_add_column(self):
        sql = sql_add_column("my_table", "new_col", "integer", nullable=True)
        assert 'ADD COLUMN IF NOT EXISTS "new_col" integer' in sql
        assert "NOT NULL" not in sql

    def test_add_column_not_null(self):
        sql = sql_add_column("my_table", "new_col", "varchar", nullable=False)
        assert "NOT NULL" in sql

    def test_add_column_with_default(self):
        sql = sql_add_column("my_table", "active", "boolean", default="true")
        assert "DEFAULT true" in sql

    def test_drop_column(self):
        sql = sql_drop_column("my_table", "old_col")
        assert 'DROP COLUMN IF EXISTS "old_col"' in sql

    def test_alter_column_type(self):
        sql = sql_alter_column_type("t", "c", "text", using='"c"::text')
        assert "TYPE text" in sql
        assert 'USING "c"::text' in sql

    def test_create_table(self):
        sql = sql_create_table("new_table", [("name", "varchar"), ("active", "boolean")])
        assert "CREATE TABLE" in sql
        assert '"new_table"' in sql
        assert '"name" varchar' in sql

    def test_drop_table(self):
        sql = sql_drop_table("old_table")
        assert "DROP TABLE IF EXISTS" in sql
        assert "CASCADE" in sql

    def test_create_index(self):
        sql = sql_create_index("idx_name", "my_table", ["col1", "col2"])
        assert "CREATE INDEX" in sql
        assert '"idx_name"' in sql

    def test_create_unique_index(self):
        sql = sql_create_index("idx_uniq", "my_table", ["email"], unique=True)
        assert "UNIQUE INDEX" in sql

    def test_move_data(self):
        sql = sql_move_data("src", "tgt", {"old_name": "new_name", "old_val": "new_val"})
        assert 'INSERT INTO "tgt"' in sql
        assert 'SELECT' in sql
        assert 'FROM "src"' in sql

    def test_update_xmlids(self):
        sql = sql_update_xmlids("old.model", "new.model")
        assert "ir_model_data" in sql
        assert "new.model" in sql

    def test_update_ir_model(self):
        sql = sql_update_ir_model("old.model", "new.model")
        assert "ir_model" in sql
        assert "ir_model_fields" in sql

    def test_vacuum(self):
        sql = sql_vacuum("my_table")
        assert "VACUUM ANALYZE" in sql

    def test_escape_literal_basic(self):
        assert _escape_literal("hello") == "hello"

    def test_escape_literal_apostrophe(self):
        assert _escape_literal("it's") == "it''s"

    def test_escape_literal_in_xmlids(self):
        sql = sql_update_xmlids("model.o'malley", "model.new")
        assert "o''malley" in sql
        assert "model.new" in sql

    def test_escape_literal_in_ir_model(self):
        sql = sql_update_ir_model("x.old'name", "x.new'name")
        assert "old''name" in sql
        assert "new''name" in sql

    def test_if_table_exists_escapes_table_name(self):
        sql = sql_add_column("tab'le", "col", "integer")
        assert "tab''le" in sql
        assert "information_schema" in sql
