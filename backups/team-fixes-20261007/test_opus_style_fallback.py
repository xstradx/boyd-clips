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
import os
import json
import shutil
import subprocess

import pytest
import yaml

from boydclips import captions, llm, narrated_open, pipeline, readiness, render
from boydclips.config import CONFIG_PATH, Config, apply_profile, load_config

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
    """Stages that would spend a non-DeepSeek login in this profile.

    OpenAI/Anthropic live behind the backend/fallback/watch keys; the Grok
    packaging re-score is its own switch (`analysis.grok_critic`) and is just as
    foreign to a DeepSeek-only run.
    """
    routes = []
    if cfg.get("analysis.backend") == "claude_cli":
        routes.append("analysis:claude_cli")
    if cfg.get("analysis.fallback.enabled"):
        routes.append("analysis:codex-fallback")
    if cfg.get("analysis.watch_backend") == "codex_cli":
        routes.append("watch:codex_cli")
    if cfg.get("analysis.backend") == "codex_cli" and not cfg.get("analysis.provider"):
        routes.append("analysis:chatgpt-login")
    if cfg.get("analysis.grok_critic"):
        routes.append("packaging:grok-critic")
    return routes


def test_deepseek_profile_has_no_openai_route():
    deep = _resolve("deepseek")
    assert openai_routes(deep) == []
    assert deep.get("analysis.backend") == "codex_cli"
    assert deep.get("analysis.model") == "deepseek-v4-pro"
    assert deep.get("analysis.provider.name") == "deepseek"
    assert deep.get("analysis.watch_backend") == "main"
    assert deep.get("analysis.active_profile") == "deepseek"
    assert deep.get("analysis.grok_critic") is False
    # profile isolation: the opus flat keys (Sol watch judge, Claude brain) that
    # are not restated by this profile must be cleared, not inherited
    assert deep.get("analysis.watch_model") is None
    assert deep.get("analysis.fallback.enabled") is False


def test_opus_return_is_one_key_and_restores_the_judge():
    opus = _resolve("opus")
    assert opus.get("analysis.backend") == "claude_cli"
    assert opus.get("analysis.model") == "claude-opus-5-5"
    assert opus.get("analysis.watch_backend") == "codex_cli"
    assert opus.get("analysis.watch_model") == "gpt-6.1-sol"
    assert opus.get("analysis.grok_critic") is True
    # the DeepSeek provider must not leak back into the Claude profile
    assert opus.get("analysis.provider") is None
    # positive control: the checker really does see the OpenAI route it must
    assert "watch:codex_cli" in openai_routes(opus)
    assert "packaging:grok-critic" in openai_routes(opus)


class _DeepSeekBrain:
    name = "codex_cli"
    model = "deepseek-v4-pro"
    supports_images = False


def test_live_config_is_opus():
    """The shipped config/pipeline.yaml (not a copy) runs the Opus profile.

    Nathan switched back from DeepSeek-only on 2026-10-07 once Claude usage
    returned. The Codex judge and Grok critic are expected live here.
    """
    cfg = load_config()
    assert cfg.get("analysis.active_profile") == "opus"
    assert cfg.get("analysis.backend") == "claude_cli"
    assert cfg.get("analysis.model") == "claude-opus-5-5"
    assert cfg.get("analysis.provider") is None
    assert "watch:codex_cli" in openai_routes(cfg)


def test_deepseek_profile_is_deepseek_only_end_to_end():
    """Selecting `deepseek` in the shipped config resolves to DeepSeek-only."""
    cfg = _resolve("deepseek")
    assert cfg.get("analysis.active_profile") == "deepseek"
    assert cfg.get("analysis.backend") == "codex_cli"
    assert cfg.get("analysis.model") == "deepseek-v4-pro"
    assert cfg.get("analysis.provider.name") == "deepseek"
    assert cfg.get("analysis.watch_backend") == "main"
    assert cfg.get("analysis.grok_critic") is False
    assert openai_routes(cfg) == []
    route = llm.routing(cfg, _DeepSeekBrain())
    assert route == {
        "profile": "deepseek", "backend": "codex_cli", "model": "deepseek-v4-pro",
        "provider": "deepseek", "supports_images": False, "watch_backend": "main",
        "watch_model": "deepseek-v4-pro", "fallback_model": "",
    }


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


# fingerprint alias -> (which node holds it, the real config key it maps to)
MUTATION_PATH = {
    "body_speed": ("short", "speed"),
    "watermark_png": ("short", "watermark"),
    "watermark_opacity": ("short", "watermark_opacity"),
    "caption_motion": ("rail", "motion"),
    "caption_mode": ("rail", "mode"),
    "max_words": ("rail", "max_words"),
    "hard_max_words": ("rail", "hard_max_words"),
    "forbid_single": ("rail", "forbid_single_word_cards"),
}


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
    """Negative controls: an old caption/layout/watermark config must fail.

    Each alias is written at the *real* key the fingerprint reads, so the test
    proves the alias mapping, not a stray copy: e.g. the glide rail's key is
    `rail.motion`, not `rail.caption_motion`.
    """
    data = _raw()
    sh = data["output"]["short"]
    node, real_key = MUTATION_PATH[key]
    target = sh["captions"]["rail"] if node == "rail" else sh
    assert real_key in target, f"{real_key!r} is not the live key for {key!r}"
    target[real_key] = legacy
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


# ------------------------------------------------- 3. review blocker/status

def test_readiness_refuses_an_unresolved_editorial_blocker():
    """Missing vision is a review gate, not a pass: readiness must refuse."""
    with pytest.raises(readiness.ReadinessError, match="unresolved blockers"):
        readiness._require_qc(
            {"editorial_review": {"blockers": ["the brain cannot view images"]}})
    # negative control: an empty blocker list does not trip THIS gate
    with pytest.raises(readiness.ReadinessError) as exc:
        readiness._require_qc({"editorial_review": {"blockers": []}})
    assert "unresolved blockers" not in str(exc.value)


def test_vision_watch_blocker_gates_on_capability_not_prose():
    class Brain:
        def __init__(self, supports, model):
            self.supports_images = supports
            self.name = "codex_cli"
            self.model = model

    class Pipe:
        def __init__(self, cfg, brain):
            self.cfg = cfg
            self.analyzer = type("A", (), {"backend": brain})()

    deep = _resolve("deepseek")
    reason = pipeline.Pipeline._vision_watch_blocker(Pipe(deep, Brain(False, "deepseek-v4-pro")))
    assert reason and "cannot view images" in reason and "deepseek-v4-pro" in reason
    # positive control: a vision brain runs the watch, so there is no blocker
    assert pipeline.Pipeline._vision_watch_blocker(Pipe(deep, Brain(True, "claude-opus-5-5"))) is None
    assert pipeline.Pipeline._vision_watch_blocker(Pipe(deep, None)) is None


def test_daily_record_writes_the_review_required_status(tmp_path):
    """The day's record must say editorial_review_required, not review_ready."""
    data = _raw()
    data["paths"]["logs"] = str(tmp_path / "logs")
    holder = type("Pipe", (), {})()
    holder.cfg = Config(data)
    holder._analyzer = None
    path = pipeline.Pipeline._write_daily_record(
        holder, [], [], ["wN: editorial review required: no vision"],
        "editorial_review_required")
    rec = json.loads(path.read_text(encoding="utf-8"))
    assert rec["status"] == "editorial_review_required"
    assert "editorial review required" in rec["failures"][0]


# ------------------------------------------- 4. bounded shared render smoke

def test_shared_glide_renderer_emits_a_real_caption_clip(tmp_path):
    """One bounded local smoke: the shared glide rail burns onto a real file.

    No full video is rebuilt - a 1.2 s colour source is captioned by the exact
    renderer the pipeline uses, so the shared style is proven to produce a
    playable artifact, not just matching config numbers.
    """
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("ffmpeg not on PATH; shared-render smoke needs it")
    cfg = _resolve("deepseek")
    stylecfg = copy.deepcopy(cfg.require("output.short.captions"))
    stylecfg.update(stylecfg.pop("rail"))
    style = captions.resolve_style(stylecfg)
    assert style.get("motion") == "glide"
    stream = [{"i": k, "t": 0.3 * k, "e": 0.3 * k + 0.25, "w": w, "speaker": s}
              for k, (w, s) in enumerate(
                  [("You", "boyd"), ("were", "boyd"), ("late", "boyd"), ("again", "defendant")])]
    cards = captions.plan_captions(stream, style)["cards"]
    ass = tmp_path / "shared_glide.ass"
    render.build_rail_ass(cards, style, 1.2, ass)
    assert r"\move(" in ass.read_text(encoding="utf-8")     # the glide lives here
    out = tmp_path / "caption_smoke.mp4"
    # Match the production renderer's bundled font resolution. Without this,
    # libass can substitute a wider system font despite Anton measurements.
    font_dir = os.path.relpath(captions.FONT_DIR, tmp_path).replace("\\", "/")
    proc = subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", "color=c=0x101018:s=1080x1920:d=1.2:r=30",
         "-vf", f"ass=shared_glide.ass:fontsdir='{font_dir}'", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-t", "1.2", "caption_smoke.mp4"],
        cwd=str(tmp_path), capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr[-500:]
    assert out.is_file() and out.stat().st_size > 2000
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        prof = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", "caption_smoke.mp4"],
            cwd=str(tmp_path), capture_output=True, text=True, timeout=60)
        if prof.returncode == 0 and prof.stdout.strip():
            assert 1.0 <= float(prof.stdout.strip()) <= 1.4
