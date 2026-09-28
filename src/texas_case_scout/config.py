"""Load the packaged versioned config without Boyd config or credentials."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

from . import SCHEMA_VERSION, SYSTEM_VERSION

CAPABILITIES = frozenset({
    "live_discovery", "research", "youtube_search", "scoring", "records_requests",
})


@dataclass(frozen=True)
class ScoutConfig:
    database_path: Path
    system_version: str = SYSTEM_VERSION
    config_version: int = 1
    schema_version: int = SCHEMA_VERSION
    jurisdiction: str = "TX"
    lookback_days: int = 90
    candidate_limit: int = 10
    discovery_enabled: bool = False
    research_enabled: bool = False
    youtube_enabled: bool = False
    scoring_enabled: bool = False


def load_config(path: Path | None = None, *, database_path: Path | None = None) -> ScoutConfig:
    """Custom relative paths use the config directory; defaults use the cwd.

    An explicit database override is always relative to the cwd. Loading config
    never creates directories, opens databases, or reads secrets.
    """
    if path is None:
        raw = files("texas_case_scout").joinpath(
            "defaults/TEXAS_CASE_SCOUT_V1.json"
        ).read_text(encoding="utf-8")
        base = Path.cwd()
    else:
        path = Path(path).resolve()
        raw = path.read_text(encoding="utf-8")
        base = path.parent
    data = json.loads(raw)
    expected = {"system_version", "config_version", "schema_version", "jurisdiction",
                "database_path", "capabilities"}
    if isinstance(data, dict) and data.get("config_version") in {2, 3, 4}:
        expected.add("discovery")
    if not isinstance(data, dict) or set(data) != expected:
        raise ValueError("Scout config must contain exactly the documented V1 keys")
    if type(data["config_version"]) is not int or data["config_version"] not in {1, 2, 3, 4}:
        raise ValueError("unsupported config_version")
    for key, value in (("system_version", SYSTEM_VERSION),
                       ("schema_version", SCHEMA_VERSION), ("jurisdiction", "TX")):
        if type(data[key]) is not type(value) or data[key] != value:
            raise ValueError(f"unsupported {key}: {data[key]!r}")
    capabilities = data["capabilities"]
    allowed = {1: set(), 2: {"live_discovery"}, 3: {"live_discovery", "research"},
               4: {"live_discovery", "research", "youtube_search", "scoring"}}[data["config_version"]]
    if (not isinstance(capabilities, dict) or set(capabilities) != CAPABILITIES
            or any(type(value) is not bool or (key not in allowed and value is not False)
                   for key, value in capabilities.items())):
        raise ValueError("unsupported capabilities must remain false")
    discovery = data.get("discovery", {"lookback_days": 90, "candidate_limit": 10})
    if not isinstance(discovery, dict) or set(discovery) != {"lookback_days", "candidate_limit"}:
        raise ValueError("invalid discovery configuration")
    for key, maximum in (("lookback_days", 365), ("candidate_limit", 10)):
        if type(discovery[key]) is not int or not 1 <= discovery[key] <= maximum:
            raise ValueError(f"invalid {key}")
    configured = data["database_path"]
    if not isinstance(configured, str) or not configured.strip() or configured == ":memory:":
        raise ValueError("database_path must name a persistent SQLite file")
    resolved = Path(database_path) if database_path is not None else base / configured
    return ScoutConfig(database_path=resolved.resolve(), config_version=data["config_version"],
                       lookback_days=discovery["lookback_days"], candidate_limit=discovery["candidate_limit"],
                       discovery_enabled=capabilities["live_discovery"], research_enabled=capabilities["research"],
                       youtube_enabled=capabilities["youtube_search"], scoring_enabled=capabilities["scoring"])
