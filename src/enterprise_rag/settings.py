"""Project settings, read from .env and config/companies.yaml."""

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    sec_user_agent: str
    data_dir: Path = Path("data")
    companies_file: Path = Path("config/companies.yaml")

    @field_validator("sec_user_agent")
    @classmethod
    def must_be_real_contact(cls, value: str) -> str:
        if "@" not in value or "example.com" in value:
            raise ValueError("set SEC_USER_AGENT in .env to your real name and email")
        return value


class CompanyConfig(BaseModel):
    filings_per_company: int = Field(gt=0)
    tickers: list[str] = Field(min_length=1)


def load_companies(path: Path) -> CompanyConfig:
    return CompanyConfig(**yaml.safe_load(path.read_text(encoding="utf-8")))
