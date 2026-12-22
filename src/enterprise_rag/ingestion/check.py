"""Check the downloaded data before building on it.

Run: python -m enterprise_rag.ingestion.check
"""

import json
import sys
from collections import Counter
from pathlib import Path

from enterprise_rag.ingestion.models import read_manifest
from enterprise_rag.settings import Settings, load_companies

MIN_FILING_BYTES = 100_000  # a real 10-K is far larger; error pages are small


def find_problems(data_dir: Path, tickers: list[str], per_company: int) -> list[str]:
    manifest = data_dir / "manifest.jsonl"
    if not manifest.exists():
        return ["no manifest found; run the download first"]
    filings = read_manifest(manifest)
    problems = []

    counts = Counter(f.ticker for f in filings)
    for ticker in tickers:
        if counts[ticker] != per_company:
            problems.append(f"{ticker}: expected {per_company} filings, found {counts[ticker]}")
        facts = data_dir / "xbrl" / f"{ticker}.json"
        try:
            if not json.loads(facts.read_text(encoding="utf-8")).get("facts"):
                problems.append(f"{ticker}: XBRL file has no figures")
        except (OSError, ValueError):
            problems.append(f"{ticker}: XBRL file is missing or unreadable")

    for (ticker, year), n in Counter((f.ticker, f.fiscal_year) for f in filings).items():
        if year is None:
            problems.append(f"{ticker}: {n} filing(s) without a fiscal year")
        elif n > 1:
            problems.append(f"{ticker}: {n} filings for fiscal year {year}")

    for filing in filings:
        path = data_dir / filing.local_path
        if not path.exists():
            problems.append(f"{filing.ticker}: missing file {filing.local_path}")
        elif path.stat().st_size < MIN_FILING_BYTES:
            problems.append(f"{filing.ticker}: {filing.local_path} is suspiciously small")
    return problems


def main() -> int:
    settings = Settings()
    companies = load_companies(settings.companies_file)
    problems = find_problems(settings.data_dir, companies.tickers, companies.filings_per_company)
    if problems:
        print(f"{len(problems)} problem(s):")
        print("\n".join(f"  - {p}" for p in problems))
        return 1
    total = len(companies.tickers) * companies.filings_per_company
    print(f"All checks passed: {total} filings from {len(companies.tickers)} companies.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
