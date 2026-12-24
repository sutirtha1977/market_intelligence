"""Environment-backed settings.

Values come from real environment variables first, then from an untracked
`.env` file in the project root (see `.env.example`). Secrets never live in
source control.
"""

import getpass
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"


def _read_env_file(path: Path) -> dict[str, str]:
    """Parse simple KEY=VALUE lines; `#` comments and blank lines are ignored."""
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


_FILE_VALUES = _read_env_file(ENV_FILE)


def get_setting(name: str, default: str | None = None) -> str | None:
    """Return a setting from the environment, then `.env`, then `default`."""
    return os.environ.get(name) or _FILE_VALUES.get(name) or default


def database_settings() -> dict[str, str | int | None]:
    """PostgreSQL connection settings.

    The password is optional: without one, libpq falls back to `~/.pgpass`
    or to the server's trust/peer rules.
    """
    return {
        "host": get_setting("MI_DB_HOST", "localhost"),
        "port": int(get_setting("MI_DB_PORT", "5432")),
        "dbname": get_setting("MI_DB_NAME", "market_intelligence"),
        "user": get_setting("MI_DB_USER", getpass.getuser()),
        "password": get_setting("MI_DB_PASSWORD"),
    }
