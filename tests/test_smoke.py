"""Day 1 checks: environment and fixture, not the future ingestion pipeline."""
import json
import subprocess
import sys
import tomllib
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import load_workbook
import fuel

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def test_package_version():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert fuel.__version__ == project["project"]["version"]
    assert (3, 12) <= sys.version_info[:2] < (3, 14)


def test_fixture_shape_and_counts():
    expected = json.loads((FIXTURES / "expected.json").read_text())
    wb = load_workbook(FIXTURES / "synthetic_prices.xlsx", read_only=True)
    try:
        assert wb.sheetnames == ["Synthetic with tax", "Synthetic without tax"]
        values = []
        for ws in wb.worksheets:
            assert ws["A1"].value.startswith("SYNTHETIC")
            assert ws["B4"].value == "EUR/1000 L"
            assert ws["D4"].value == "EUR/L"
            assert ws["E4"].value == "EUR/tonne"
            values.extend(value for row in ws.iter_rows(min_row=5, max_row=ws.max_row - 1,
                                                        min_col=2, max_col=6, values_only=True)
                          for value in row)
        assert sum(v is not None for v in values) == expected["candidate_cells"]
        assert values.count(None) == expected["blank_price_cells"]
        assert expected["accepted"] + expected["rejected"] + expected["out_of_scope"] == expected["candidate_cells"]
    finally:
        wb.close()


def test_fixture_edge_cases():
    wb = load_workbook(FIXTURES / "synthetic_prices.xlsx", read_only=True)
    try:
        ws = wb["Synthetic with tax"]
        assert ws["A5"].value == datetime(2024, 1, 1)
        assert ws["A6"].value == "2024-01-08"
        assert ws["A7"].value == "bad-date"
        assert ws["C6"].value == 0
        assert ws["B8"].value == "not-a-price"
        assert ws["C8"].value == -5
        assert ws["F2"].value == "XX"
        assert ws["D6"].value is None
    finally:
        wb.close()


def test_inspector_cli():
    result = subprocess.run([sys.executable, str(ROOT / "scripts/inspect_workbook.py"),
                             str(FIXTURES / "synthetic_prices.xlsx"), "--rows", "5", "--columns", "6"],
                            capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    assert len(data["sha256"]) == 64
    assert len(data["sheets"]) == 2
    assert data["sheets"][0]["preview"][4][1] == 1750


@pytest.mark.parametrize("option,value", [("--rows", "0"), ("--columns", "101")])
def test_inspector_rejects_excessive_bounds(option, value):
    result = subprocess.run([sys.executable, str(ROOT / "scripts/inspect_workbook.py"),
                             str(FIXTURES / "synthetic_prices.xlsx"), option, value],
                            capture_output=True, text=True)
    assert result.returncode != 0
    assert "Preview bounds" in result.stderr
