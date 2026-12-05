from __future__ import annotations

from app.tools import calculator, lookup


def test_calculator_arithmetic():
    assert calculator("2 + 3 * 4") == "14"
    assert calculator("(125 + 75) / 4") == "50"
    assert calculator("90 / 4") == "22.5"
    assert calculator("2 ** 10") == "1024"
    assert calculator("10 / 3") == "3.333333"


def test_calculator_rejects_unsafe_expressions():
    assert calculator("__import__('os').system('ls')").startswith("error:")
    assert calculator("2**9999").startswith("error:")


def test_lookup_valid_and_unknown_keys():
    assert lookup("price_widget") == "25"
    assert lookup("tax_rate_percent") == "18"
    unknown = lookup("nonexistent_key")
    assert unknown.startswith("error: unknown key 'nonexistent_key'")
    assert "price_widget" in unknown
