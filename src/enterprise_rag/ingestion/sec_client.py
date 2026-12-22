"""Small SEC EDGAR client: identifies itself, stays under the rate limit, retries."""

import time

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/{name}"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{document}"

MIN_SECONDS_BETWEEN_REQUESTS = 0.2  # 5 per second; the SEC's limit is 10


def _is_temporary(error: BaseException) -> bool:
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code == 429 or error.response.status_code >= 500
    return isinstance(error, httpx.TransportError)


class SecClient:
    def __init__(self, user_agent: str, transport: httpx.BaseTransport | None = None):
        self._http = httpx.Client(
            headers={"User-Agent": user_agent},
            timeout=60,
            follow_redirects=True,
            transport=transport,
        )
        self._last_request = 0.0

    def __enter__(self) -> "SecClient":
        return self

    def __exit__(self, *_: object) -> None:
        self._http.close()

    @retry(
        retry=retry_if_exception(_is_temporary),
        stop=stop_after_attempt(4),
        wait=wait_exponential(min=1, max=30),
        reraise=True,
    )
    def get(self, url: str) -> httpx.Response:
        pause = MIN_SECONDS_BETWEEN_REQUESTS - (time.monotonic() - self._last_request)
        if pause > 0:
            time.sleep(pause)
        self._last_request = time.monotonic()
        response = self._http.get(url)
        response.raise_for_status()
        return response

    def ticker_to_cik(self) -> dict[str, int]:
        rows = self.get(TICKERS_URL).json().values()
        return {row["ticker"]: int(row["cik_str"]) for row in rows}

    def annual_reports(self, cik: int, count: int) -> tuple[str, list[dict[str, str]]]:
        """Return the company name and its newest 10-Ks. Amendments (10-K/A) are left out."""
        data = self.get(SUBMISSIONS_URL.format(name=f"CIK{cik:010d}.json")).json()
        found = _pick_10ks(data["filings"]["recent"])
        # Busy filers push older 10-Ks into extra files, newest first.
        for extra in data["filings"].get("files", []):
            if len(found) >= count:
                break
            found += _pick_10ks(self.get(SUBMISSIONS_URL.format(name=extra["name"])).json())
        found.sort(key=lambda f: f["reportDate"], reverse=True)
        return data["name"], found[:count]


def _pick_10ks(table: dict[str, list]) -> list[dict[str, str]]:
    """The SEC sends columns; turn the 10-K entries into rows."""
    fields = ("accessionNumber", "filingDate", "reportDate", "primaryDocument")
    return [
        {field: table[field][i] for field in fields}
        for i, form in enumerate(table["form"])
        if form == "10-K"
    ]
