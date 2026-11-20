import logging
from functools import lru_cache
from typing import Optional
from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


def normalize_origin(raw: str) -> Optional[str]:
    """Reduce a configured origin to the exact form browsers send.

    The browser's ``Origin`` header is always ``scheme://host[:port]`` — no
    trailing slash, no path — and Starlette's CORS middleware compares it
    byte-for-byte. A value pasted straight from the address bar
    (``https://app.vercel.app/``) therefore never matches, the preflight is
    rejected, and the browser reports only "Failed to fetch". Normalising here
    makes that common paste work instead of failing silently.

    Returns None for entries that cannot be an origin (empty, ``*``, or a bare
    hostname with no scheme — guessing http vs https would be wrong half the
    time).
    """
    value = raw.strip().strip("\"'").strip()
    if not value or value == "*":
        return None
    parts = urlsplit(value)
    if not parts.scheme or not parts.netloc:
        return None
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Defaults to a local SQLite file so the app runs with zero external
    # services. Docker Compose overrides this with a Postgres URL via env.
    database_url: str = "sqlite:///./signalgraph.db"
    github_token: str = ""
    mock_mode: bool = True

    # Same-day co-adoption (live mode only): for a sample of stargazers, count the other repos
    # they starred that UTC day via GitHub GraphQL. GitHub spends ~1 s per user, so this adds
    # roughly 10-30 s per analysis (capped at 30 s). Disable to skip the co-adoption signal.
    coadoption_enabled: bool = True
    coadoption_max_users: int = 60

    # Comma-separated origins allowed to call the API. Defaults to local dev;
    # a deployed frontend runs on a different origin and must be listed here or
    # the browser blocks every request.
    cors_allow_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    @property
    def cors_origins(self) -> list[str]:
        origins: list[str] = []
        for raw in self.cors_allow_origins.split(","):
            if not raw.strip():
                continue
            origin = normalize_origin(raw)
            if origin is None:
                # allow_credentials=True makes "*" invalid per the CORS spec —
                # browsers reject a wildcard origin on credentialed requests —
                # so it is dropped along with anything that is not an origin.
                # Log it: a dropped entry otherwise shows up only as a
                # browser-side "Failed to fetch" with no server-side trace.
                logger.warning("Ignoring CORS origin %r: not scheme://host[:port]", raw.strip())
                continue
            if origin not in origins:
                origins.append(origin)
        return origins or ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
