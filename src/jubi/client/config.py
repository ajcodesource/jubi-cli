import json
import os
from pathlib import Path

from platformdirs import user_config_path

DEFAULT_API_URL = "http://127.0.0.1:8000"


def config_file() -> Path:
    return user_config_path("jubi") / "config.json"


def _read() -> dict[str, str | None]:
    """Return the saved config, or {} if there's no file yet."""
    path = config_file()
    if not path.exists():
        return {}
    return json.loads(path.read_text())


def load() -> dict[str, str | None]:
    """Return {"api_url": str, "api_key": str | None}.

    api_url precedence: JUBI_API_URL env var > config file > DEFAULT_API_URL.
    """
    config_info = {"api_url": DEFAULT_API_URL, "api_key": None}
    env_url = os.environ.get("JUBI_API_URL")
    env_api = os.environ.get("JUBI_API_KEY")

    file_config = _read()
    config_info["api_url"] = (
        DEFAULT_API_URL
        if file_config.get("api_url") is None
        else file_config.get("api_url")
    )
    config_info["api_key"] = (
        file_config.get("api_key") if file_config.get("api_key") else None
    )

    if env_url:
        config_info["api_url"] = env_url

    if env_api:
        config_info["api_key"] = env_api

    return config_info


def save(api_url: str, api_key: str) -> None:
    """Write both values to config_file() as JSON, readable only by you."""
    config = config_file()
    config.parent.mkdir(parents=True, exist_ok=True)

    fd = os.open(config, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)

    with os.fdopen(fd, "w") as f:
        json.dump({"api_url": api_url, "api_key": api_key}, f)
