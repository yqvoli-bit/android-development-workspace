"""Application settings loaded from environment variables (never hardcode secrets)."""
import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
FRONTEND_DIR = PROJECT_ROOT / "frontend"
ENV_FILE = PROJECT_ROOT / ".env"


def load_env_file(path: Path) -> None:
    """Load KEY=VALUE pairs from a .env file into os.environ.

    Variables already set in the real environment take precedence. Values are
    never printed or logged. A missing file is not an error.
    """
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


load_env_file(ENV_FILE)


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("LAILU_APP_NAME", "Lailu")
    env: str = os.getenv("LAILU_ENV", "development")
    version: str = "0.2.0"


settings = Settings()
