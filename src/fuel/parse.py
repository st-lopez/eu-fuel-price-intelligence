"""Explicit-layout XLSX reader. Only the synthetic profile is verified in Day 2.

Never infer historical Commission worksheet layout from the synthetic fixture.
Unrecognised workbooks fail closed rather than silently manufacturing facts.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from fuel.download import MAX_BYTES, sha256_file, _check_workbook


class WorkbookSchemaError(ValueError):
    """The workbook is incompatible with the explicitly selected source adapter."""


@dataclass(frozen=True)
class PriceCandidate:
    observation_date_raw: object
    country_raw: object
    product_raw: object
    unit_raw: object
    price_raw: object
    tax_basis: str
    source_hash: str
    source_sheet: str
    source_cell: str


@dataclass(frozen=True)
class ParsedWorkbook:
    candidates: tuple[PriceCandidate, ...]
    blank_price_cells: int
    observation_rows: int
    source_hash: str

    @property
    def candidate_cells(self) -> int:
        return len(self.candidates)


# This is the layout WE constructed in tests/fixtures/build_fixture.py.
# The official European Commission XLSX is not guaranteed to use these rows.
SYNTHETIC_SHEETS = {
    "Synthetic with tax": "WITH_TAX",
    "Synthetic without tax": "WITHOUT_TAX",
}
MAX_CELLS = 2_000_000


def parse_synthetic_workbook(path: Path) -> ParsedWorkbook:
    """Convert nonblank workbook price cells into source-attributed candidates.

    Date, product, country and price validation is intentionally delegated to
    normalise.py and quality.py. No invalid nonblank candidate is dropped here.
    """
    path = Path(path)
    if path.suffix.lower() != ".xlsx" or path.stat().st_size > MAX_BYTES:
        raise WorkbookSchemaError("Expected XLSX file smaller than 25 MiB")
    _check_workbook(path)
    checksum = sha256_file(path)
    wb = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        if set(wb.sheetnames) != set(SYNTHETIC_SHEETS):
            raise WorkbookSchemaError("Unknown sheet layout: only synthetic fixture profile is supported")
        candidates: list[PriceCandidate] = []
        blanks = 0
        observation_rows = 0
        for sheet_name, tax_basis in SYNTHETIC_SHEETS.items():
            ws = wb[sheet_name]
            if ws.max_column != 6 or ws.max_row < 6:
                raise WorkbookSchemaError(f"Unexpected shape in sheet {sheet_name}")
            if ws.max_row * ws.max_column > MAX_CELLS:
                raise WorkbookSchemaError("Workbook exceeds configured processing limit")
            rows = ws.iter_rows(values_only=True)
            title = next(rows)
            countries = next(rows)
            products = next(rows)
            units = next(rows)
            if not isinstance(title[0], str) or not title[0].startswith("SYNTHETIC"):
                raise WorkbookSchemaError("Source did not identify as synthetic data")
            if countries[0] != "Date" or products[0] is not None or units[0] is not None:
                raise WorkbookSchemaError("Unexpected synthetic header layout")
            if any(c is None or p is None or u is None for c, p, u in
                   zip(countries[1:], products[1:], units[1:])):
                raise WorkbookSchemaError("Missing synthetic column metadata")
            for row_index, row in enumerate(rows, start=5):
                # Exclude an explanatory footer, but not invalid dated data rows.
                if row[0] == "End of synthetic fixture" and all(v is None for v in row[1:]):
                    continue
                if row[0] is None and all(v is None for v in row[1:]):
                    continue
                observation_rows += 1
                for col in range(1, 6):
                    value = row[col]
                    if value is None:
                        blanks += 1
                        continue
                    candidates.append(PriceCandidate(
                        observation_date_raw=row[0],
                        country_raw=countries[col], product_raw=products[col],
                        unit_raw=units[col], price_raw=value, tax_basis=tax_basis,
                        source_hash=checksum, source_sheet=sheet_name,
                        source_cell=f"{get_column_letter(col + 1)}{row_index}",
                    ))
        return ParsedWorkbook(tuple(candidates), blanks, observation_rows, checksum)
    finally:
        wb.close()


def parse_workbook(path: Path, *, profile: str) -> ParsedWorkbook:
    """Dispatch strictly by a named, verified layout (no automatic guessing)."""
    if profile != "synthetic":
        raise WorkbookSchemaError(
            "Real Commission historical workbook layout is not verified; "
            "inspect its sheet names and headers before adding an adapter"
        )
    return parse_synthetic_workbook(path)
