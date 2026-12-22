"""Download 10-Ks and reported figures.

Run: python -m enterprise_rag.ingestion.download [--tickers NVDA AMD]
Safe to run again: files already on disk are not downloaded twice.
"""

import argparse
import html
import re
import sys
from pathlib import Path

import httpx

from enterprise_rag.ingestion.models import Filing, read_manifest, write_manifest
from enterprise_rag.ingestion.sec_client import ARCHIVE_URL, FACTS_URL, SecClient
from enterprise_rag.settings import Settings, load_companies

_FISCAL_YEAR = re.compile(
    r'<ix:nonNumeric\b[^>]*\bname="dei:DocumentFiscalYearFocus"[^>]*>(.*?)</ix:nonNumeric>',
    re.IGNORECASE | re.DOTALL,
)


def fiscal_year(document: str) -> int | None:
    """Read the fiscal year from the tag the company put in its own filing."""
    match = _FISCAL_YEAR.search(document)
    if not match:
        return None
    text = html.unescape(re.sub(r"<[^>]+>", "", match.group(1))).strip()
    return int(text) if re.fullmatch(r"\d{4}", text) else None


def _save(path: Path, content: bytes) -> None:
    """Write through a temporary file so an interrupted run leaves no half-written filing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".part")
    temporary.write_bytes(content)
    temporary.replace(path)


def download_company(
    client: SecClient, ticker: str, cik: int, count: int, data_dir: Path
) -> list[Filing]:
    company, reports = client.annual_reports(cik, count)
    filings = []
    for report in reports:
        accession = report["accessionNumber"]
        url = ARCHIVE_URL.format(
            cik=cik, accession=accession.replace("-", ""), document=report["primaryDocument"]
        )
        relative = Path("raw") / ticker / f"{accession}.html"
        path = data_dir / relative
        if not path.exists():
            _save(path, client.get(url).content)
        filings.append(
            Filing(
                ticker=ticker,
                company=company,
                cik=cik,
                accession_no=accession,
                form="10-K",
                filing_date=report["filingDate"],
                period_end=report["reportDate"],
                fiscal_year=fiscal_year(path.read_text(encoding="utf-8", errors="replace")),
                source_url=url,
                local_path=relative.as_posix(),
            )
        )
    facts = data_dir / "xbrl" / f"{ticker}.json"
    if not facts.exists():
        _save(facts, client.get(FACTS_URL.format(cik=cik)).content)
    return filings


def run(client: SecClient, tickers: list[str], count: int, data_dir: Path) -> list[str]:
    """Download every company and return the tickers that failed."""
    data_dir.mkdir(parents=True, exist_ok=True)
    manifest = data_dir / "manifest.jsonl"
    filings = read_manifest(manifest) if manifest.exists() else []
    ciks = client.ticker_to_cik()
    failed = []
    for ticker in tickers:
        if ticker not in ciks:
            print(f"{ticker}: FAILED, ticker not found at the SEC")
            failed.append(ticker)
            continue
        try:
            new = download_company(client, ticker, ciks[ticker], count, data_dir)
        except httpx.HTTPError as error:
            print(f"{ticker}: FAILED, {error}")
            failed.append(ticker)
            continue
        filings = [f for f in filings if f.ticker != ticker] + new
        write_manifest(manifest, filings)
        print(f"{ticker}: {len(new)} filings, fiscal years {[f.fiscal_year for f in new]}")
    return failed


def main() -> int:
    parser = argparse.ArgumentParser(description="Download 10-K filings from the SEC")
    parser.add_argument("--tickers", nargs="+", help="only these companies")
    args = parser.parse_args()

    settings = Settings()
    companies = load_companies(settings.companies_file)
    tickers = [t.upper() for t in args.tickers] if args.tickers else companies.tickers
    try:
        with SecClient(settings.sec_user_agent) as client:
            failed = run(client, tickers, companies.filings_per_company, settings.data_dir)
    except httpx.HTTPError as error:
        print(f"Could not reach the SEC: {error}")
        print("A 403 usually means SEC_USER_AGENT is missing a real name and email.")
        return 1
    if failed:
        print(f"\nFailed: {', '.join(failed)}. Run the same command again to retry.")
        return 1
    print("\nAll done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
