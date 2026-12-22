"""The record kept for every downloaded filing."""

from pathlib import Path

from pydantic import BaseModel


class Filing(BaseModel):
    ticker: str
    company: str
    cik: int
    accession_no: str
    form: str
    filing_date: str
    period_end: str
    fiscal_year: int | None  # as the company labels it, not the calendar year
    source_url: str
    local_path: str  # relative to the data folder


def read_manifest(path: Path) -> list[Filing]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [Filing.model_validate_json(line) for line in lines if line.strip()]


def write_manifest(path: Path, filings: list[Filing]) -> None:
    ordered = sorted(filings, key=lambda f: (f.ticker, f.period_end))
    path.write_text("".join(f.model_dump_json() + "\n" for f in ordered), encoding="utf-8")
