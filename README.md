# Enterprise RAG

Question answering over SEC 10-K filings, with citations.

**Status:** step 1, data download.

## Setup

Requires [uv](https://docs.astral.sh/uv/), which also installs Python 3.12 if you don't have it.

```bash
uv sync
cp .env.example .env             # Windows: copy .env.example .env
```

Open `.env` and enter your real name and email. The SEC blocks scripts that don't identify themselves.

## Download the data

```bash
uv run python -m enterprise_rag.ingestion.download --tickers NVDA   # try one company first
uv run python -m enterprise_rag.ingestion.download                  # all 20
uv run python -m enterprise_rag.ingestion.check                     # confirm the data is complete
```

Files are saved in `data/`, which Git ignores:

- `raw/<ticker>/`: original filings, never edited
- `xbrl/<ticker>.json`: reported figures, used later to check answers
- `manifest.jsonl`: one line of details per filing

To change the companies, edit `config/companies.yaml`.

## Tests

```bash
uv run pytest
uv run ruff check .
```
