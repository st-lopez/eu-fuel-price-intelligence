"""Unit, identifier, valid-date and failure-path contract tests."""
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from fuel.normalise import OutOfScopeError, ValidationError, normalise
from fuel.parse import parse_synthetic_workbook

FIXTURE = Path(__file__).parent / "fixtures" / "synthetic_prices.xlsx"


@pytest.fixture
def petrol():
    return parse_synthetic_workbook(FIXTURE).candidates[0]


def test_convert_eur_per_1000_l_without_float_rounding(petrol):
    row = normalise(petrol)
    assert row.key == (date(2024, 1, 1), "IE", "PETROL_95", "WITH_TAX")
    assert row.original_value == Decimal("1750")
    assert row.price_eur_per_litre == Decimal("1.750")
    assert row.source_cell == "B5"


def test_eur_per_litre_unmodified(petrol):
    row = normalise(replace(petrol, product_raw="Diesel", price_raw=1.7,
                            unit_raw="EUR/L", tax_basis="WITHOUT_TAX"))
    assert row.price_eur_per_litre == Decimal("1.7")
    assert row.original_unit == "EUR/L"


@pytest.mark.parametrize("source,expected", [("EL", "GR"), ("UK", "GB"), ("de", "DE")])
def test_country_aliases_are_explicit(petrol, source, expected):
    assert normalise(replace(petrol, country_raw=source)).country_code == expected


@pytest.mark.parametrize("value,reason", [
    ("bad-date", "invalid_date"), ("2024-02-30", "invalid_date"),
    (datetime(2024, 1, 1, 12), "invalid_date"),
])
def test_bad_dates(petrol, value, reason):
    with pytest.raises(ValidationError) as caught:
        normalise(replace(petrol, observation_date_raw=value))
    assert caught.value.reason == reason


@pytest.mark.parametrize("field,value,reason", [
    ("country_raw", "XX", "unknown_country"),
    ("product_raw", "unknown fuel", "unknown_product"),
    ("tax_basis", "INVALID", "unknown_tax_basis"),
    ("unit_raw", "EUR/tonne", "unsupported_unit"),
    ("price_raw", "not-a-price", "invalid_price"),
    ("price_raw", -5, "invalid_price"),
    ("price_raw", 0, "invalid_price"),
    ("price_raw", float("inf"), "invalid_price"),
    ("price_raw", float("nan"), "invalid_price"),
    ("price_raw", True, "invalid_price"),
])
def test_invalid_contract_values(petrol, field, value, reason):
    with pytest.raises(ValidationError) as caught:
        normalise(replace(petrol, **{field: value}))
    assert caught.value.reason == reason


def test_known_other_fuel_is_not_a_quarantined_error(petrol):
    with pytest.raises(OutOfScopeError, match="out-of-scope"):
        normalise(replace(petrol, product_raw="Fuel oil", unit_raw="EUR/tonne"))


def test_canonical_key_omits_price_to_allow_source_revision(petrol):
    a = normalise(petrol)
    b = normalise(replace(petrol, price_raw=1800))
    assert a.key == b.key
    assert a.price_eur_per_litre != b.price_eur_per_litre
