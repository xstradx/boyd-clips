"""Configuration loading. Every knob lives in config/pipeline.yaml; secrets
live in config/.env. Nothing else in the package reads either file directly."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config" / "pipeline.yaml"
ENV_PATH = ROOT / "config" / ".env"
SPEC_VERSION = "1.1.0"

# Must match the `scores` object in analyze.SCORE_SCHEMA — both read the one
# definition in editorial.DIMENSIONS (BOYD_EDITORIAL_V2).
from .editorial import DIMENSIONS as _EDITORIAL_DIMENSIONS  # noqa: E402

RUBRIC_DIMENSIONS = frozenset(_EDITORIAL_DIMENSIONS)

# The keys a production profile may set. A profile answers "which model runs
# every stage" in one place, so a DeepSeek-only run cannot silently leave a
# Claude or Codex stage live (and the Opus return is one key).
PROFILE_KEYS = ("backend", "model", "provider", "fallback",
                "watch_backend", "watch_model", "watch_effort")

PROFILE_DEFAULT = "opus"


def apply_profile(data: dict[str, Any]) -> str:
    """Resolve analysis.profile into the flat analysis.* keys every reader uses.

    Returns the active profile name. A config with no `analysis.profiles` block
    is untouched (the flat keys already are the configuration). Values are
    replaced, not merged: a profile either states a key or inherits the flat
    default, so two profiles cannot half-overlap into a third route.
    """
    analysis = data.get("analysis")
    if not isinstance(analysis, dict):
        return ""
    profiles = analysis.get("profiles")
    if not isinstance(profiles, dict) or not profiles:
        return str(analysis.get("profile") or "")
    name = str(analysis.get("profile") or PROFILE_DEFAULT)
    chosen = profiles.get(name)
    if not isinstance(chosen, dict):
        raise ValueError(
            f"analysis.profile is {name!r} but analysis.profiles has "
            f"{sorted(profiles)}; a production profile must name a real one"
        )
    for key in PROFILE_KEYS:
        if key in chosen:
            analysis[key] = chosen[key]
    if not analysis.get("backend"):
        raise ValueError(f"analysis profile {name!r} leaves analysis.backend unset")
    analysis["active_profile"] = name
    return name


def production_config_path() -> Path:
    return CONFIG_PATH


class Config:
    """Dot-and-bracket access over the YAML tree, with path resolution."""

    def __init__(self, data: dict[str, Any]):
        self._data = data

    def __getitem__(self, key: str) -> Any:
        return self._data[key]

    def get(self, dotted: str, default: Any = None) -> Any:
        """cfg.get('output.short.max_duration_s')"""
        node: Any = self._data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def require(self, dotted: str) -> Any:
        sentinel = object()
        value = self.get(dotted, sentinel)
        if value is sentinel:
            raise KeyError(f"missing required config key: {dotted}")
        return value

    def path(self, dotted: str) -> Path:
        """Resolve a configured relative path against the project root."""
        p = Path(self.require(dotted))
        return p if p.is_absolute() else ROOT / p

    @property
    def root(self) -> Path:
        return ROOT


def load_env() -> None:
    """Minimal .env loader — avoids a python-dotenv dependency.

    Does not overwrite variables already present in the environment, so a shell
    export or CI secret always wins over the file.
    """
    if not ENV_PATH.exists():
        return
    for raw in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


class _UniqueKeyLoader(yaml.SafeLoader):
    """safe_load that refuses a key repeated in one mapping.

    Audit 2026-09-29: pipeline.yaml carried `analysis.cli_attempts` twice;
    PyYAML silently keeps the last copy, so an edit to the first one would
    have been ignored with no error - the silent-degrade class CLAUDE.md
    warns about."""


def _unique_mapping(loader: yaml.SafeLoader, node: yaml.MappingNode, deep: bool = False) -> dict:
    seen: dict[Any, int] = {}
    for key_node, _value in node.value:
        key = loader.construct_object(key_node, deep=deep)
        line = key_node.start_mark.line + 1
        if key in seen:
            raise ValueError(f"duplicate config key {key!r} at line {line} (first at line {seen[key]})")
        seen[key] = line
    return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


def load_config(path: Path | None = None) -> Config:
    load_env()
    cfg_path = path or CONFIG_PATH
    if not cfg_path.exists():
        raise FileNotFoundError(f"config not found: {cfg_path}")
    data = yaml.load(cfg_path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    apply_profile(data)
    cfg = Config(data)
    _validate(cfg)
    return cfg


def _validate(cfg: Config) -> None:
    """Fail loudly at startup rather than three stages into a nightly run."""
    mode = cfg.get("autonomy.mode")
    if mode not in {"manual", "assisted", "auto"}:
        raise ValueError(f"autonomy.mode must be manual|assisted|auto, got {mode!r}")

    model_calls = int(cfg.require("analysis.max_model_calls_per_run"))
    if model_calls < 1:
        raise ValueError("analysis.max_model_calls_per_run must be at least 1")

    image_calls = int(cfg.require("output.max_thumbnail_images_per_run"))
    if image_calls < 3:
        raise ValueError("output.max_thumbnail_images_per_run must be at least 3 for A/B/C")

    weights = cfg.require("analysis.rubric_weights")
    total = sum(weights.values())
    if total != 100:
        raise ValueError(
            f"analysis.rubric_weights must sum to 100, got {total}. "
            "Scores are computed against these weights and will be meaningless otherwise."
        )

    # The names matter as much as the sum. Scoring indexes the model's output
    # by these keys, so a renamed weight that still totals 100 passes startup
    # and then raises KeyError mid-run — after both API calls have been paid
    # for, which is exactly what validating here is meant to prevent.
    if set(weights) != RUBRIC_DIMENSIONS:
        missing = RUBRIC_DIMENSIONS - set(weights)
        unknown = set(weights) - RUBRIC_DIMENSIONS
        raise ValueError(
            "analysis.rubric_weights keys must match the scoring schema exactly. "
            f"missing={sorted(missing) or 'none'}, unknown={sorted(unknown) or 'none'}"
        )

    short_max = cfg.require("output.short.max_duration_s")
    if short_max > 180:
        raise ValueError(
            f"output.short.max_duration_s is {short_max}; YouTube rejects a "
            "Short longer than 3 minutes (180 s)."
        )

    lf = cfg.require("output.longform")
    if lf["min_duration_s"] >= lf["max_duration_s"]:
        raise ValueError("output.longform.min_duration_s must be < max_duration_s")


def prompt_text(name: str) -> tuple[str, str, str]:
    """Load a prompt file, returning (version, system, user_template).

    Prompt files carry YAML front matter and are split on the '# SYSTEM' and
    '# USER' headers. Versions get stamped into every clip manifest so a
    published clip can always be traced to the exact instructions that made it.
    """
    path = ROOT / "prompts" / f"{name}.md"
    raw = path.read_text(encoding="utf-8")

    version = "unknown"
    if raw.startswith("---"):
        _, front, raw = raw.split("---", 2)
        meta = yaml.safe_load(front) or {}
        version = str(meta.get("version", "unknown"))

    if "# SYSTEM" not in raw or "# USER" not in raw:
        raise ValueError(f"prompt {name} must contain '# SYSTEM' and '# USER' sections")

    _, rest = raw.split("# SYSTEM", 1)
    system, user = rest.split("# USER", 1)
    return version, system.strip(), user.strip()
