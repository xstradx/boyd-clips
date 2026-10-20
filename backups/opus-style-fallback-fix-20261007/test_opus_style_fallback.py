"""DeepSeek production profile + shared-style parity (2026-10-07).

Two durable contracts, both with negative controls:

1. analysis.profile selects *every* model stage. The `deepseek` profile must
   have no OpenAI/Anthropic route left live anywhere, and `opus` must return
   with the same one-key switch.
2. The mechanical Short style (stack, caption rail/glide, watermark, speed,
   delivery encode) is one set of values, read by the canonical pipeline and
   the narrated-opener helper alike - frozen against the accepted render.
"""

from __future__ import annotations

import copy

import pytest
import yaml

from boydclips import llm, narrated_open
from boydclips.config import CONFIG_PATH, Config, apply_profile

# Values measured on the accepted 2026-10-05 poll-worker Short and the approved
# glide renderer recovered from its narrated_open build_open_v2.py.
ACCEPTED_STYLE = {
    "body_speed": 1.10,
    "opening_speed": 1.25,
    "watermark_png": "ttt_bug_solid.png",
    "watermark_opacity": 0.24,      # the approved "barely there" alpha, dead centre
    "watermark_width_frac": 0.41,
    "watermark_position": "center",
    "caption_motion": "glide",
    "caption_mode": "karaoke",
    "caption_style": "smart",
    "caption_sides": {},
    "min_words": 2,
    "max_words": 4,
    "hard_max_words": 4,
    "forbid_single": True,
    "active_color": "&H000000FF",
    "primary_color": "&H00FFFFFF",
    "intermediate_crf": 10,
    "delivery": {"width": 1440, "height": 2560, "crf": 11, "preset": "slow",
                 "maxrate": "28M", "scale_flags": "lanczos+accurate_rnd+full_chroma_int"},
}


def _raw() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def _resolve(profile: str) -> Config:
    data = _raw()
    data["analysis"]["profile"] = profile
    apply_profile(data)
    return Config(data)


def style_fingerprint(cfg: Config) -> dict:
    """The shared mechanical style, as the canonical pipeline reads it."""
    sh = cfg.get("output.short")
    rail = sh["captions"]["rail"]
    return {
        "body_speed": sh["speed"],
        "watermark_png": str(sh["watermark"]).rsplit("/", 1)[-1],
        "watermark_opacity": sh["watermark_opacity"],
        "watermark_width_frac": sh["watermark_width_frac"],
        "watermark_position": sh["watermark_position"],
        "caption_motion": rail["motion"],
        "caption_mode": rail["mode"],
        "caption_style": rail["style"],
        "caption_sides": rail["side_by_speaker"],
        "min_words": rail["min_words"],
        "max_words": rail["max_words"],
        "hard_max_words": rail["hard_max_words"],
        "forbid_single": rail["forbid_single_word_cards"],
        "active_color": rail["active_color"],
        "primary_color": rail["primary_color"],
        "intermediate_crf": sh["encode"]["crf"],
        "delivery": {k: sh["delivery"][k] for k in ACCEPTED_STYLE["delivery"]},
    }


# --------------------------------------------------------------- 1. routing

def openai_routes(cfg: Config) -> list[str]:
    """Stages that would spend an OpenAI/Anthropic login in this profile."""
    routes = []
    if cfg.get("analysis.backend") == "claude_cli":
        routes.append("analysis:claude_cli")
    if cfg.get("analysis.fallback.enabled"):
        routes.append("analysis:codex-fallback")
    if cfg.get("analysis.watch_backend") == "codex_cli":
        routes.append("watch:codex_cli")
    if cfg.get("analysis.backend") == "codex_cli" and not cfg.get("analysis.provider"):
        routes.append("analysis:chatgpt-login")
    return routes


def test_deepseek_profile_has_no_openai_route():
    deep = _resolve("deepseek")
    assert openai_routes(deep) == []
    assert deep.get("analysis.backend") == "codex_cli"
    assert deep.get("analysis.model") == "deepseek-v4-pro"
    assert deep.get("analysis.provider.name") == "deepseek"
    assert deep.get("analysis.watch_backend") == "main"
    assert deep.get("analysis.active_profile") == "deepseek"


def test_opus_return_is_one_key_and_restores_the_judge():
    opus = _resolve("opus")
    assert opus.get("analysis.backend") == "claude_cli"
    assert opus.get("analysis.model") == "claude-opus-5-5"
    assert opus.get("analysis.watch_backend") == "codex_cli"
    assert opus.get("analysis.watch_model") == "gpt-6.1-sol"
    # positive control: the checker really does see the OpenAI route it must
    assert "watch:codex_cli" in openai_routes(opus)


def test_unknown_profile_is_refused():
    data = _raw()
    data["analysis"]["profile"] = "gpt-6"
    with pytest.raises(ValueError):
        apply_profile(data)


def test_config_without_profiles_is_untouched():
    """The flat keys stay the fallback, so removing the block is the rollback."""
    data = _raw()
    data["analysis"].pop("profiles")
    data["analysis"].pop("profile")
    assert apply_profile(data) == ""
    assert data["analysis"]["backend"] == "claude_cli"


def test_routing_fingerprint_names_the_live_route():
    deep = _resolve("deepseek")

    class TextOnly:
        name = "codex_cli"
        model = "deepseek-v4-pro"
        supports_images = False

    route = llm.routing(deep, TextOnly())
    assert route["profile"] == "deepseek"
    assert route["supports_images"] is False
    assert route["watch_backend"] == "main"
    assert route["fallback_model"] == ""
    assert llm.routing(_resolve("opus"), None)["fallback_model"] == "gpt-6.1-sol"


# ------------------------------------------------------------ 2. style parity

def test_pipeline_style_matches_the_accepted_reference():
    want = {k: v for k, v in ACCEPTED_STYLE.items() if k != "opening_speed"}
    assert style_fingerprint(_resolve("opus")) == want
    # the profile switch must not move the picture: same style in DeepSeek mode
    assert style_fingerprint(_resolve("deepseek")) == want


def test_opener_helper_reads_the_shared_watermark_and_speed():
    opus = _resolve("opus")
    assert narrated_open.OPENING_SPEED == ACCEPTED_STYLE["opening_speed"]
    assert narrated_open.watermark_alpha() == opus.get("output.short.watermark_opacity")
    # the body speed and the opener speed are deliberately different policies
    assert opus.get("output.short.speed") != narrated_open.OPENING_SPEED


@pytest.mark.parametrize("key,legacy", [
    ("body_speed", 1.15),                       # pre-2026-10-05 default
    ("watermark_png", "wm_brand_halo_40.png"),  # the replaced halo watermark
    ("watermark_opacity", 0.45),
    ("caption_motion", "pop"),                  # not the glide rail
    ("caption_mode", "pop_color"),
    ("max_words", 3),                           # two-word lines were the old limit
    ("hard_max_words", 3),
    ("forbid_single", False),
])
def test_parity_fixture_rejects_drifted_settings(key, legacy):
    """Negative controls: an old caption/layout/watermark config must fail."""
    data = _raw()
    sh = data["output"]["short"]
    if key in ("caption_motion", "caption_mode", "max_words", "hard_max_words", "forbid_single"):
        sh["captions"]["rail"][key] = legacy
    else:
        sh[key] = legacy
    got = style_fingerprint(Config(data))
    want = {k: v for k, v in ACCEPTED_STYLE.items() if k != "opening_speed"}
    assert got != want
    assert got[key] == legacy


def test_parity_fixture_rejects_a_moved_delivery_encode():
    data = _raw()
    data["output"]["short"]["delivery"]["enabled"] = False
    data["output"]["short"]["delivery"]["maxrate"] = "12M"
    cfg = Config(data)
    got = style_fingerprint(cfg)
    assert got["delivery"] != ACCEPTED_STYLE["delivery"]
    assert cfg.get("output.short.delivery.enabled") is False


def test_age_and_opener_are_not_global_recipes():
    """The brief must not force an age tag or an opener on every story."""
    text = (CONFIG_PATH.parents[1] / "prompts" / "editorial_direction.md").read_text(encoding="utf-8").lower()
    assert "optional" in text and "age" in text
    assert "never mechanically repeat" in (CONFIG_PATH.parents[1] / "src/boydclips/narrated_open.py"
                                           ).read_text(encoding="utf-8").lower()
    # no flat config switch may force an opener/age on every Short
    sh = _raw()["output"]["short"]
    assert not any(k in sh for k in ("always_narrate", "always_age", "force_opener"))
