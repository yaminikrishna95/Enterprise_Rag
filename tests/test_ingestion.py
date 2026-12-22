import httpx
import pytest

from enterprise_rag.ingestion import sec_client
from enterprise_rag.ingestion.check import find_problems
from enterprise_rag.ingestion.download import fiscal_year, run
from enterprise_rag.ingestion.models import read_manifest
from enterprise_rag.ingestion.sec_client import SecClient


def table(*rows):
    keys = ("form", "accessionNumber", "filingDate", "reportDate", "primaryDocument")
    return {key: [row[i] for row in rows] for i, key in enumerate(keys)}


def page(year):
    tag = f'<ix:nonNumeric contextRef="c" name="dei:DocumentFiscalYearFocus">{year}</ix:nonNumeric>'
    return f"<html>{tag}{'x' * 120_000}</html>"


class FakeSec:
    """Answers like the SEC, with one company whose oldest 10-K sits in an extra file."""

    def __init__(self):
        self.calls = []
        self.fail_once = set()
        self.broken = set()

    def __call__(self, request):
        url = str(request.url)
        self.calls.append(url)
        assert request.headers["user-agent"] == "Test test@test.org"
        if url in self.fail_once:
            self.fail_once.remove(url)
            return httpx.Response(429)
        if any(part in url for part in self.broken):
            return httpx.Response(404)
        if url.endswith("company_tickers.json"):
            return httpx.Response(200, json={"0": {"cik_str": 42, "ticker": "ACME"}})
        if url.endswith("CIK0000000042.json") and "submissions" in url:
            recent = table(
                ("8-K", "0-25-9", "2025-05-01", "2025-05-01", "e.htm"),
                ("10-K/A", "0-25-2", "2025-04-01", "2025-01-31", "a.htm"),
                ("10-K", "0-25-1", "2025-03-01", "2025-01-31", "2025.htm"),
                ("10-K", "0-24-1", "2024-03-01", "2024-01-31", "2024.htm"),
            )
            files = [{"name": "CIK0000000042-submissions-001.json"}]
            body = {"name": "Acme Corp", "filings": {"recent": recent, "files": files}}
            return httpx.Response(200, json=body)
        if url.endswith("submissions-001.json"):
            old = table(("10-K", "0-23-1", "2023-03-01", "2023-01-31", "2023.htm"))
            return httpx.Response(200, json=old)
        if "companyfacts" in url:
            return httpx.Response(200, json={"facts": {"us-gaap": {}}})
        return httpx.Response(200, text=page(int(url[-8:-4]) - 1))


@pytest.fixture
def sec(monkeypatch):
    monkeypatch.setattr(sec_client, "MIN_SECONDS_BETWEEN_REQUESTS", 0)
    monkeypatch.setattr(SecClient.get.retry, "sleep", lambda _: None)
    fake = FakeSec()
    client = SecClient("Test test@test.org", transport=httpx.MockTransport(fake))
    return fake, client


def test_downloads_three_10ks_and_skips_the_amendment(sec, tmp_path):
    _, client = sec
    assert run(client, ["ACME"], 3, tmp_path) == []
    filings = read_manifest(tmp_path / "manifest.jsonl")
    assert [f.accession_no for f in filings] == ["0-23-1", "0-24-1", "0-25-1"]
    # The company's own label is kept, even when it differs from the calendar year.
    assert [f.fiscal_year for f in filings] == [2022, 2023, 2024]
    assert filings[0].source_url.endswith("/edgar/data/42/0231/2023.htm")
    assert find_problems(tmp_path, ["ACME"], 3) == []


def test_second_run_does_not_download_files_again(sec, tmp_path):
    fake, client = sec
    run(client, ["ACME"], 3, tmp_path)
    fake.calls.clear()
    run(client, ["ACME"], 3, tmp_path)
    assert not [u for u in fake.calls if "Archives" in u or "companyfacts" in u]
    assert len(read_manifest(tmp_path / "manifest.jsonl")) == 3


def test_retries_when_the_sec_says_slow_down(sec, tmp_path):
    fake, client = sec
    fake.fail_once.add(sec_client.TICKERS_URL)
    assert run(client, ["ACME"], 3, tmp_path) == []


def test_reports_failures_and_carries_on(sec, tmp_path):
    fake, client = sec
    fake.broken.add("2024.htm")
    assert run(client, ["NOPE", "ACME"], 3, tmp_path) == ["NOPE", "ACME"]


def test_check_finds_damaged_data(sec, tmp_path):
    _, client = sec
    run(client, ["ACME"], 3, tmp_path)
    (tmp_path / "raw/ACME/0-24-1.html").write_text("error page")
    (tmp_path / "raw/ACME/0-23-1.html").unlink()
    (tmp_path / "xbrl/ACME.json").write_text("not json")
    problems = "\n".join(find_problems(tmp_path, ["ACME", "GONE"], 3))
    for expected in ("suspiciously small", "missing file", "unreadable", "GONE: expected 3"):
        assert expected in problems


def test_fiscal_year_handles_nested_tags_and_absence():
    tag = '<ix:nonNumeric name="dei:DocumentFiscalYearFocus" id="a"><span>2025</span>'
    assert fiscal_year(tag + "</ix:nonNumeric>") == 2025
    assert fiscal_year("<html></html>") is None
