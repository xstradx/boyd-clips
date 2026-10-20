"""LAB COPY of tools/intro_scenes.py (2026-10-12): adds the "handoff" scene (live footage after the card that runs into
the hearing's first frame) and a still-hold limit. Production is unchanged.

The case-file intro's scenes: one set of rules for the planner (house_plan.check_scenes) and the renderer
(house_intro), so what the planner allows is exactly what the renderer can play.

Nathan 2026-10-03, on the intro always playing freeze -> desk -> paper -> card: *"is that still a template?? id want
it to make it"*. The editor composes the intro from these pieces, each starting on a word of the narration.
"""
from __future__ import annotations

SCENE_KINDS = ("live", "replay", "freeze", "desk", "paper", "card", "handoff")
CLASSIC = ("freeze", "desk", "paper", "card")           # the order every intro played before 2026-10-03
REPLAY_S = (1.5, 8.0)                                   # a replay's length, seconds
MAX_REPLAYS = 2


def scenes_of(intro: dict) -> list[dict]:
    """The intro's scenes in play order; a plan without them plays the classic order from its beats."""
    if intro.get("scenes"):
        return [dict(x) for x in intro["scenes"]]
    b = intro.get("beats", {})
    return [{"kind": "live", "at": ""}] + [{"kind": k, "at": b.get(k, "")} for k in CLASSIC]


def problems(sc: list[dict], span=None, off=None) -> list[str]:
    """Why these scenes cannot be played (empty = playable). span = the footage [s0, s1] a replay must sit in;
    off = {"defendant": [[a, b], ...], "boyd": [...]}, stretches where that tile is black."""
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
    for k in ("live", "freeze", "desk", "paper", "card", "handoff"):
        if kinds.count(k) > 1:
            out.append(f"intro scene {k} appears {kinds.count(k)} times (at most once)")
    if kinds.count("replay") > MAX_REPLAYS:
        out.append(f"the intro has more than {MAX_REPLAYS} replays")
    for i, k in enumerate(kinds):
        if k == "freeze" and (i == 0 or kinds[i - 1] != "live"):
            out.append("intro freeze must come right after live (it freezes the live frame)")
        if k == "paper" and (i == 0 or kinds[i - 1] != "desk"):
            out.append("intro paper must come right after desk (the camera moves across the desk to it)")
    if "handoff" in kinds and kinds[-1] != "handoff":
        out.append("intro handoff must be the last scene (it runs into the hearing's first frame)")
    if "card" in kinds and kinds[-1] != "card" and not (kinds[-1] == "handoff" and kinds[-2] == "card"):
        out.append("intro card must be the last scene, or be followed only by the handoff")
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


MAX_STILL_S = 3.5                                       # LAB: a freeze or card may hold at most this long


def still_holds(sc: list[dict], word_t: dict, dur: float, leads=None) -> list[str]:
    """LAB: the held scenes (freeze, card) that would hold longer than MAX_STILL_S, given each scene word's time in
    the intro (word_t: lower-case word -> seconds, from the planner's words/s estimate or the take) and the intro's
    length. The planner warns and picks a later word, or adds a handoff after the card."""
    leads = leads or {"freeze": -0.2, "desk": -0.3, "handoff": -0.3}
    st = [0.0 if not x.get("at") else word_t.get(str(x["at"]).lower().strip(".,"), 0.0) + leads.get(x["kind"], 0.0)
          for x in sc]
    out = []
    for i, x in enumerate(sc):
        if x.get("kind") not in ("freeze", "card"):
            continue
        end = next((st[j] for j in range(i + 1, len(sc)) if sc[j].get("kind") != "paper"), dur)
        if end - st[i] > MAX_STILL_S:
            out.append(f"intro {x['kind']} on {x.get('at')!r} holds {end - st[i]:.1f} s (max {MAX_STILL_S:g})")
    return out
