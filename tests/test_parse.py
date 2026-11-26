"""Source-cell parsing tests using actual Excel cell values and layouts."""
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import load_workbook
from fuel.parse import WorkbookSchemaError, parse_workbook, parse_synthetic_workbook
from fuel.download import DownloadError

FIXTURE = Path(__file__).parent / "fixtures" / "synthetic_prices.xlsx"


def test_fixture_source_locations_and_counts():
    parsed = parse_workbook(FIXTURE, profile="synthetic")
    assert parsed.candidate_cells == 14
    assert parsed.blank_price_cells == 16
    assert parsed.observation_rows == 6
    assert len(parsed.source_hash) == 64
    first = parsed.candidates[0]
    assert first.source_sheet == "Synthetic with tax"
    assert first.source_cell == "B5"
    assert first.observation_date_raw == datetime(2024, 1, 1)
    assert first.price_raw == 1750
    assert first.country_raw == "IE"
    assert first.unit_raw == "EUR/1000 L"
    assert first.tax_basis == "WITH_TAX"
    assert parsed.candidates[-1].source_sheet == "Synthetic without tax"


def test_malformed_price_and_date_not_silently_discarded():
    parsed = parse_synthetic_workbook(FIXTURE)
    by_cell = {(c.source_sheet, c.source_cell): c for c in parsed.candidates}
    assert by_cell["Synthetic with tax", "B7"].observation_date_raw == "bad-date"
    assert by_cell["Synthetic with tax", "B8"].price_raw == "not-a-price"
    assert by_cell["Synthetic with tax", "C8"].price_raw == -5


def test_unverified_real_adapter_fails_closed():
    with pytest.raises(WorkbookSchemaError, match="not verified"):
        parse_workbook(FIXTURE, profile="official")


def test_corrupt_or_wrong_workbook_rejected(tmp_path):
    fake = tmp_path / "wrong.xlsx"
    fake.write_bytes(b"not an Excel workbook")
    with pytest.raises(DownloadError):
        parse_synthetic_workbook(fake)
    wb = load_workbook(FIXTURE)
    wb["Synthetic with tax"]["A1"] = "not recognised"
    altered = tmp_path / "altered.xlsx"
    wb.save(altered)
    wb.close()
    with pytest.raises(WorkbookSchemaError, match="synthetic"):
        parse_synthetic_workbook(altered)


def test_blank_date_with_nonblank_value_remains_candidate(tmp_path):
    wb = load_workbook(FIXTURE)
    wb["Synthetic with tax"]["A6"] = None
    modified = tmp_path / "missing-date.xlsx"
    wb.save(modified)
    wb.close()
    parsed = parse_synthetic_workbook(modified)
    candidate = next(c for c in parsed.candidates if c.source_cell == "B6")
    assert candidate.observation_date_raw is None
