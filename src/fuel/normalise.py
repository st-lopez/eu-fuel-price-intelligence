"""Explicit country/product/date/unit contract for eligible fuel observations."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
import re

from fuel.parse import PriceCandidate


class ValidationError(ValueError):
    """A source observation violates a named validation rule."""

    def __init__(self, reason: str, detail: str):
        self.reason = reason
        super().__init__(detail)


class OutOfScopeError(ValueError):
    """Recognised source product not covered by current MVP."""


# Current EU 27 members; no claim about historic coverage in the source file.
EU27 = frozenset({
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE",
    "GR", "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT",
    "RO", "SK", "SI", "ES", "SE",
})
# Historic UK observations only if verified by actual source; alias if present.
COUNTRY_ALIASES = {"EL": "GR", "UK": "GB"}
KNOWN_COUNTRIES = EU27 | {"GB"}
PRODUCTS = {"Eurosuper 95": "PETROL_95", "Diesel": "DIESEL"}
OTHER_PRODUCTS = frozenset({"Fuel oil"})
UNITS = {"EUR/1000 L": Decimal(1000), "EUR/L": Decimal(1)}
ISO_RE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


@dataclass(frozen=True)
class NormalisedPrice:
    observation_date: date
    country_code: str
    product_code: str
    tax_basis: str
    original_value: Decimal
    original_unit: str
    price_eur_per_litre: Decimal
    source_hash: str
    source_sheet: str
    source_cell: str

    @property
    def key(self) -> tuple[date, str, str, str]:
        """Future PostgreSQL uniqueness grain (not a database operation)."""
        return (self.observation_date, self.country_code, self.product_code, self.tax_basis)


def _date(value: object) -> date:
    if isinstance(value, datetime):
        if value.time() != time(0, 0):
            raise ValidationError("invalid_date", "Date-time has a non-midnight time")
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and ISO_RE.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise ValidationError("invalid_date", "Not a calendar date") from exc
    raise ValidationError("invalid_date", "Expected native Excel date or YYYY-MM-DD")


def normalise(candidate: PriceCandidate) -> NormalisedPrice:
    """Convert one parsed candidate, explicitly rejecting unsupported inputs.

    Known other products are out of scope BEFORE trying to normalise their units.
    This is not a generic Excel-to-price conversion engine.
    """
    if not isinstance(candidate.product_raw, str):
        raise ValidationError("unknown_product", "Missing or non-text product header")
    product_raw = candidate.product_raw.strip()
    if product_raw in OTHER_PRODUCTS:
        raise OutOfScopeError(f"Known out-of-scope product: {product_raw}")
    try:
        product = PRODUCTS[product_raw]
    except KeyError as exc:
        raise ValidationError("unknown_product", f"Unrecognised product: {product_raw}") from exc

    if not isinstance(candidate.country_raw, str):
        raise ValidationError("unknown_country", "Non-text country code")
    country = candidate.country_raw.strip().upper()
    country = COUNTRY_ALIASES.get(country, country)
    if country not in KNOWN_COUNTRIES:
        raise ValidationError("unknown_country", f"Unsupported country: {country}")
    if candidate.tax_basis not in ("WITH_TAX", "WITHOUT_TAX"):
        raise ValidationError("unknown_tax_basis", "Unsupported tax basis")

    observation_date = _date(candidate.observation_date_raw)
    if not isinstance(candidate.unit_raw, str) or candidate.unit_raw.strip() not in UNITS:
        raise ValidationError("unsupported_unit", f"Unsupported unit: {candidate.unit_raw!s}")
    unit = candidate.unit_raw.strip()

    if isinstance(candidate.price_raw, bool) or candidate.price_raw is None:
        raise ValidationError("invalid_price", "Price is missing or boolean")
    try:
        original = Decimal(str(candidate.price_raw))
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError("invalid_price", "Price is not decimal numeric") from exc
    if not original.is_finite() or original <= 0:
        raise ValidationError("invalid_price", "Price must be finite and positive")

    return NormalisedPrice(
        observation_date=observation_date, country_code=country,
        product_code=product, tax_basis=candidate.tax_basis,
        original_value=original, original_unit=unit,
        price_eur_per_litre=original / UNITS[unit],
        source_hash=candidate.source_hash, source_sheet=candidate.source_sheet,
        source_cell=candidate.source_cell,
    )
