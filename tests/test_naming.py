"""Tests for naming utilities."""

from odoo_shift.utils.naming import (
    camel_to_snake,
    extract_module_from_xmlid,
    extract_name_from_xmlid,
    is_magic_column,
    model_to_table,
    normalize_model_name,
    table_to_model,
)


def test_model_to_table():
    assert model_to_table("res.partner") == "res_partner"
    assert model_to_table("account.move.line") == "account_move_line"
    assert model_to_table("base") == "base"


def test_table_to_model():
    assert table_to_model("res_partner") == "res.partner"
    assert table_to_model("account_move_line") == "account.move.line"


def test_is_magic_column():
    assert is_magic_column("id")
    assert is_magic_column("create_uid")
    assert is_magic_column("write_date")
    assert not is_magic_column("name")
    assert not is_magic_column("partner_id")


def test_normalize_model_name():
    assert normalize_model_name("  Res.Partner  ") == "res.partner"


def test_extract_module_from_xmlid():
    assert extract_module_from_xmlid("base.res_partner") == "base"
    assert extract_module_from_xmlid("no_module") == ""


def test_extract_name_from_xmlid():
    assert extract_name_from_xmlid("base.res_partner") == "res_partner"
    assert extract_name_from_xmlid("no_module") == "no_module"


def test_camel_to_snake():
    assert camel_to_snake("CamelCase") == "camel_case"
    assert camel_to_snake("HTMLParser") == "h_t_m_l_parser"
    assert camel_to_snake("already_snake") == "already_snake"
