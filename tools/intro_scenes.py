"""The case-file intro's scenes: one set of rules for the planner (house_plan.check_scenes) and the renderer
(house_intro), so what the planner allows is exactly what the renderer can play.

Nathan 2026-10-03, on the intro always playing freeze -> desk -> paper -> card: *"is that still a template?? id want
it to make it"*. The editor composes the intro from these pieces, each starting on a word of the narration.

B-roll (Nathan 2026-10-12, after the stolen-car revision: *"use relevant, licensed B-roll timed to what the narrator is
describing when the existing picture would linger too long. Choose timing for each story ... Label illustrative
footage appropriately."*): a "broll" scene shows one licensed stock asset from config/broll_library.json while the
narration describes something the hearing's footage cannot show. It is always labelled ILLUSTRATIVE IMAGERY.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

SCENE_KINDS = ("live", "replay", "freeze", "desk", "paper", "card", "broll")
CLASSIC = ("freeze", "desk", "paper", "card")           # the order every intro played before 2026-10-03
REPLAY_S = (1.5, 8.0)                                   # a replay's length, seconds
MAX_REPLAYS = 2
MAX_BROLL = 3
BROLL_LABEL = "ILLUSTRATIVE IMAGERY"                    # drawn on every broll frame; no scene can change or drop it
BROLL_HOLD_S = 1.5          # a video broll may hold its last frame this long in its slot (house_intro), no longer
BROLL_LIBRARY = Path(__file__).resolve().parents[1] / "config" / "broll_library.json"
BROLL_LICENCE = ("source_url", "creator", "license", "license_url")


def scenes_of(intro: dict) -> list[dict]:
    """The intro's scenes in play order; a plan without them plays the classic order from its beats."""
    if "scenes" in intro:
        if not isinstance(intro["scenes"],list):
            raise ValueError("intro.scenes must be a list")
        return [dict(x) for x in intro["scenes"]]
    b = intro.get("beats", {})
    return [{"kind": "live", "at": ""}] + [{"kind": k, "at": b.get(k, "")} for k in CLASSIC]


def broll_library(path=None) -> dict[str, dict]:
    """The licensed B-roll catalog (config/broll_library.json): asset id -> its entry."""
    data = json.loads(Path(path or BROLL_LIBRARY).read_text(encoding="utf-8"))
    return {str(a.get("id")): dict(a) for a in data.get("assets", [])}


def broll_catalog(library: dict[str, dict]) -> str:
    """One line per asset for the planner: id, kind, what it shows (and how much usable footage a video has)."""
    out = []
    for k, a in library.items():
        extra = ""
        if a.get("kind") == "video" and a.get("usable"):
            u0, u1 = (float(v) for v in a["usable"])
            extra = f", {u1 - u0:.1f} s usable ({u0:g}-{u1:g} s)"
        out.append(f"  - {k} ({a.get('kind')}{extra}): {a.get('description', '')}")
    return "\n".join(out)


def broll_clip(scene: dict, asset: dict, slot: float) -> tuple[float, float]:
    """The asset seconds [a, b] a video broll plays at 1x: its src, else `slot` seconds from the asset's default in
    point (default_in, else the start of its usable range), never past the usable range."""
    if scene.get("src"):
        a, b = (float(v) for v in scene["src"])
        return a, b
    u0, u1 = (float(v) for v in asset["usable"])
    a = float(asset.get("default_in", u0))
    return a, min(u1, a + max(0.0, slot))


def _broll_problems(i: int, x: dict, library) -> list[str]:
    out = []
    aid = x.get("asset")
    if i == 0:
        out.append("intro broll cannot be the first scene (it illustrates a narration word, so it starts on one)")
    if "label" in x:
        out.append(f"intro broll {aid!r}: the {BROLL_LABEL} label is always drawn - remove 'label'")
    if isinstance(library, str):                          # the library could not be read: say so once per scene
        return out + [library]
    a = library.get(str(aid)) if aid else None
    if a is None:
        return out + [f"intro broll asset {aid!r} is not in config/broll_library.json"]
    for k in BROLL_LICENCE:
        if not str(a.get(k) or "").strip():
            out.append(f"intro broll asset {aid!r} has no {k} in the library (licensed stock only)")
    if a.get("kind") not in ("photo", "video"):
        out.append(f"intro broll asset {aid!r} kind {a.get('kind')!r} must be photo or video")
    if not a.get("file") or not Path(a["file"]).is_file():
        out.append(f"intro broll asset {aid!r} file {a.get('file')!r} is missing")
    src = x.get("src")
    if a.get("kind") == "photo" and src:
        out.append(f"intro broll {aid!r} is a photo: it takes no src")
    if a.get("kind") == "video":
        try:
            u0, u1 = (float(v) for v in a["usable"])
        except (KeyError, TypeError, ValueError):
            return out + [f"intro broll asset {aid!r} is a video with no usable [start, end] range in the library"]
        if src:
            try:
                s0, s1 = (float(v) for v in src)
            except (TypeError, ValueError):
                return out + [f"intro broll {aid!r} src {src!r} must be [start, end] seconds of the asset"]
            if not (math.isfinite(s0) and math.isfinite(s1) and s0 < s1):
                out.append(f"intro broll {aid!r} src {src!r} must start before it ends")
            elif not (u0 <= s0 and s1 <= u1):
                out.append(f"intro broll {aid!r} src {s0:g}-{s1:g} is outside the asset's usable range {u0:g}-{u1:g}")
        elif not u0 <= float(a.get("default_in", u0)) < u1:
            out.append(f"intro broll asset {aid!r} default_in is outside its usable range")
    return out


def problems(sc: list[dict], span=None, off=None, library=None) -> list[str]:
    """Why these scenes cannot be played (empty = playable). span = the footage [s0, s1] a replay must sit in;
    off = {"defendant": [[a, b], ...], "boyd": [...]}, stretches where that tile is black; library = the B-roll
    catalog (broll_library(); read from config/broll_library.json when a broll scene needs it). Whether a video
    broll's clip covers its slot depends on the spoken narration: house_intro checks that (BROLL_HOLD_S) and
    house_plan.check_scenes estimates it from the script."""
    if not sc:
        return ["the intro has no scenes"]
    out = []
    kinds = [x.get("kind") for x in sc]
    for k in kinds:
        if k not in SCENE_KINDS:
            out.append(f"unknown intro scene kind {k!r}")
    if sc[0].get("at"):
        out.append(f"intro scene 1 ({kinds[0]}) starts the intro: its 'at' must be empty")
    for i, x in enumerate(sc[1:], 2):
        if not str(x.get("at", "")).strip():
            out.append(f"intro scene {i} ({x.get('kind')}) needs the narration word it starts on ('at')")
    for k in ("live", "freeze", "desk", "paper", "card"):
        if kinds.count(k) > 1:
            out.append(f"intro scene {k} appears {kinds.count(k)} times (at most once)")
    if kinds.count("replay") > MAX_REPLAYS:
        out.append(f"the intro has more than {MAX_REPLAYS} replays")
    if kinds.count("broll") > MAX_BROLL:
        out.append(f"the intro has more than {MAX_BROLL} broll scenes")
    for i, k in enumerate(kinds):
        if k == "freeze" and (i == 0 or kinds[i - 1] != "live"):
            out.append("intro freeze must come right after live (it freezes the live frame)")
        if k == "paper" and (i == 0 or kinds[i - 1] != "desk"):
            out.append("intro paper must come right after desk (the camera moves across the desk to it)")
    if "card" in kinds and kinds[-1] != "card":
        out.append("intro card must be the last scene (the slam card ends the intro)")
    if "broll" in kinds and library is None:
        try:
            library = broll_library()
        except (OSError, ValueError) as exc:
            library = f"the B-roll library {BROLL_LIBRARY} cannot be read ({type(exc).__name__}: {exc})"
    for i, x in enumerate(sc):
        if x.get("kind") == "broll":
            out.extend(_broll_problems(i, x, library))
    for x in sc:
        if x.get("kind") != "replay":
            continue
        a, b = float(x.get("a", 0)), float(x.get("b", 0))
        if x.get("tile") not in ("defendant", "boyd"):
            out.append(f"intro replay tile {x.get('tile')!r} must be defendant or boyd")
        if not REPLAY_S[0] <= b - a <= REPLAY_S[1]:
            out.append(f"intro replay {a}-{b} must be {REPLAY_S[0]:g}-{REPLAY_S[1]:g} s")
        if span is not None and not (span[0] <= a and b <= span[1]):
            out.append(f"intro replay {a}-{b} is outside the footage {list(span)}")
        for oa, ob in (off or {}).get(x.get("tile"), []) or []:
            if a < ob and oa < b:
                out.append(f"intro replay {a}-{b} shows the {x.get('tile')} tile while it is black ({oa}-{ob})")
                break
    return out
