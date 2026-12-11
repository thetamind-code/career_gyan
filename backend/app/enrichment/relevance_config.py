import yaml
from pathlib import Path

from ..config import settings


def platform_defaults() -> dict:
    with open(Path(settings.config_dir) / "platform_defaults.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def relevance_threshold() -> float:
    return float(platform_defaults().get("relevance_keyword_threshold", 2.0))
