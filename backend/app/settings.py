"""Configuration from environment variables (twelve-factor). Nothing secret is in the code or the image."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _list(name: str, default: str = "") -> list[str]:
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


@dataclass(frozen=True)
class Settings:
    database_url: str
    allowed_origins: list[str] = field(default_factory=list)
    preload_years: list[str] = field(default_factory=list)
    refresh_seconds: int = 900
    reference_max_age: int = 3600
    max_body_bytes: int = 256_000
    pool_min: int = 1
    pool_max: int = 5

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ.get("DATABASE_URL", "postgresql://ydn_api@localhost:5432/ydn"),
            allowed_origins=_list("ALLOWED_ORIGINS", "https://lrk777.github.io,http://localhost:8080"),
            preload_years=_list("PRELOAD_YEARS"),
            refresh_seconds=int(os.environ.get("DATA_REFRESH_SECONDS", "900")),
            reference_max_age=int(os.environ.get("REFERENCE_MAX_AGE", "3600")),
            max_body_bytes=int(os.environ.get("MAX_BODY_BYTES", "256000")),
            pool_min=int(os.environ.get("DB_POOL_MIN", "1")),
            pool_max=int(os.environ.get("DB_POOL_MAX", "5")),
        )
