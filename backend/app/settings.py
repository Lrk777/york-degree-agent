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
    rate_limit_per_minute: int = 600      # per client address and worker process; 0 turns it off
    trust_proxy: bool = False             # take the client address from X-Forwarded-For (behind a load balancer)
    enable_transcript_parse: bool = False # raw transcript text is not accepted unless explicitly enabled (ADR 0003)

    @classmethod
    def from_env(cls) -> "Settings":
        url = os.environ.get("DATABASE_URL")
        if not url:
            raise RuntimeError("DATABASE_URL is not set (the API needs the read-only ydn_api connection string)")
        return cls(
            database_url=url,
            allowed_origins=_list("ALLOWED_ORIGINS", "https://lrk777.github.io"),
            preload_years=_list("PRELOAD_YEARS"),
            refresh_seconds=int(os.environ.get("DATA_REFRESH_SECONDS", "900")),
            reference_max_age=int(os.environ.get("REFERENCE_MAX_AGE", "3600")),
            max_body_bytes=int(os.environ.get("MAX_BODY_BYTES", "256000")),
            pool_min=int(os.environ.get("DB_POOL_MIN", "1")),
            pool_max=int(os.environ.get("DB_POOL_MAX", "5")),
            rate_limit_per_minute=int(os.environ.get("RATE_LIMIT_PER_MINUTE", "600")),
            trust_proxy=os.environ.get("TRUST_PROXY", "") == "1",
            enable_transcript_parse=os.environ.get("ENABLE_TRANSCRIPT_PARSE", "") == "1",
        )
