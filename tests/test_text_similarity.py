"""Tests for text similarity utilities."""

from odoo_shift.utils.text_similarity import (
    combined_similarity,
    jaro_winkler_similarity,
    partial_ratio,
    token_sort_ratio,
    xmlid_similarity,
)


class TestJaroWinkler:
    def test_identical_strings(self):
        assert jaro_winkler_similarity("hello", "hello") == 1.0

    def test_empty_strings(self):
        assert jaro_winkler_similarity("", "") == 0.0
        assert jaro_winkler_similarity("hello", "") == 0.0

    def test_similar_strings(self):
        score = jaro_winkler_similarity("partner_id", "partner_contact_id")
        assert 0.5 < score < 1.0

    def test_different_strings(self):
        score = jaro_winkler_similarity("xyz", "abc")
        assert score < 0.5

    def test_common_prefix_boost(self):
        """Jaro-Winkler gives bonus for common prefix."""
        score_prefix = jaro_winkler_similarity("account_move", "account_entry")
        score_no_prefix = jaro_winkler_similarity("xyz_move", "abc_entry")
        assert score_prefix > score_no_prefix


class TestTokenSortRatio:
    def test_reordered_tokens(self):
        score = token_sort_ratio("sale_order_line", "order_line_sale")
        assert score > 0.6

    def test_identical(self):
        assert token_sort_ratio("abc", "abc") == 1.0


class TestPartialRatio:
    def test_substring_match(self):
        score = partial_ratio("partner_id", "res_partner_id")
        assert score > 0.7


class TestXmlIdSimilarity:
    def test_same_name_different_module(self):
        score = xmlid_similarity("base.res_partner", "contacts.res_partner")
        assert score == 1.0

    def test_similar_names(self):
        score = xmlid_similarity("base.model_res_partner", "base.model_res_contact")
        assert 0.4 < score < 1.0


class TestCombinedSimilarity:
    def test_high_similarity(self):
        score = combined_similarity("field_name", "field_name_new")
        assert score > 0.5

    def test_low_similarity(self):
        score = combined_similarity("abc", "xyz")
        assert score < 0.5
