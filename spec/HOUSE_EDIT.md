> **READ `docs/WHAT_WORKS.md` FIRST (Nov 2, 2026). It overrides every older conflicting rule below and elsewhere** (length targets over 8 min, titles with sentence numbers or ", Then", "never open with Judge Boyd", the defendant-left/Boyd-right thumbnail template). Every video's packaging file must carry its ticked checklist.

> Historical implementation/reference material. Read `../CODEX_HANDOFF.md`, then `../CLAUDE.md` first. Conflicting creative recipes, spending permissions and route claims below are superseded. Retain this file for technical references and historical evidence only.

# House-style long-form: the per-case EDIT_PLAN.json

**Status 2026-10-18: not the default long-form.** In the 2026-10-14 grill Nathan rejected this look (he picked
*Case-file intro, Zooms/highlights, Text cards/banners, Lighting/color* as what looked cheap) and chose **"Strip
back"**: no desk/paper intro, banners or zoom tricks, a 15-20 s narrated setup, story-decided length, Boyd plus
whoever talks. That look is built with `tools/clean_cut.py` (see SPEC section 4, Long-form, and the
`docs/verdicts/team_A_verdicts.md` 2026-10-14 entry). This file stays the renderer contract for the `boyd house`
route, which the pipeline still runs until the new recipe is ported into the planner; use it only when Nathan asks.
Its safety parts (mutes, names, facts) still apply to any long-form.

Nathan 2026-09-29, after the handcuffs and nurse long-forms: *"okay so every video from now on will be made like
that?"* -> *"okay then can you do that surgecily?"*, and *"there were still mistakes in there ... just dont
anchor"*. The nurse and handcuffs builds are historical references, not the current quality ceiling or a template: every case is planned fresh from its
own CASE_FILE.md and transcript.

Pipeline (all new files; the old `longform.build_longform` path is untouched and stays the fallback):

| step | tool | writes (in `out/review/<date>_<vid>_<start>_house/`) |
|---|---|---|
| prep | `tools/house_prep.py` | `PREP.json` (source, offset, tiles, face priors, layout breaks, span), `words_large.json` (large-v3 + case context), `track.npz`, tile cache |
| plan | `tools/house_plan.py` | `EDIT_PLAN.json` (brain + deterministic checks), `PLAN_REVIEW.txt` (story beats, overlays, every caption line) |
| review stop | a person | reads PLAN_REVIEW.txt; edits EDIT_PLAN.json if needed |
| check | `tools/house_plan.py DIR --check` (`boyd house DIR --stage check`) | re-checks the plan as edited (no brain call, the plan is not written), rewrites `PLAN_REVIEW.txt`; exit 3 while blockers remain |
| render | `boyd house DIR --stage render [--workdir "D:/Boyd Clips/house_work"] [--approve-voice]` = check, `run_chunks.py --preflight` (disk), `tools/house_intro.py`, `house_longform.py layers`, `run_chunks.py tools/house_longform.py` | `casefile_intro.mp4`, `layer_*.mov` + `layers.json` (stamped with the plan), `house_longform.mp4` |
| CLI | `boyd house DIR --stage prep|plan|check|render|all [--replan]` | |

- A plan a person reviewed or edited (its `plan_check.planner_sha256` no longer matches, a `review` block, or no stamp)
  is never replaced by a planner run - not by `--stage plan|all`, not by the pipeline hook - without `--replan`.
- The render needs ~20 GB of scratch for a 10-minute body (parts + three encodes); C: cannot hold it. `--workdir`
  renders in `<workdir>/<house folder name>/` (inputs synced from the house folder, the plan stays there; the paid
  narration and a `RENDER.json` pointer come back).
- The intro narration is ElevenLabs (credits): it is generated only with `--approve-voice` (a technical switch: ElevenLabs is a standing permission, Nathan 2026-10-21, so pass it without asking); without it the render
  stops at the intro and prints the character count. Cached intro assets are fingerprinted (`intro_assets.json`)
  and remade when the plan fields they come from change.

## Standing rules and renderer contract

Current creative direction: `prompts/editorial_direction.md`. Historical taste examples below do not require imitation. Select story-serving moves freely within the supported renderer; do not make a new global rule from a single critique.

- Edit like a pro, not a template (Nathan 2026-10-03: *"be the pro editer that edits bassed off knowing this like the
  back of their hand"*, *"sometimes it doesnt always fit perfect with the template"*). The house look is constant;
  every editing decision inside it is made fresh from this hearing's story, each with its reason. The planner's
  fields are a toolbox, not a checklist, and their counts are legibility limits, not targets. After the render, the
  watch-back (`tools/house_watch.py`) reviews the finished video as a viewer and can send it back for one revision.
- The intro is composed per video (2026-10-03, *"is that still a template?? id want it to make it"*):
  `intro.scenes` is an ordered list of live / replay / freeze / desk / paper / card / broll, each starting on a
  narration word; the rules both the planner and house_intro enforce are in `tools/intro_scenes.py` (freeze right
  after live, paper right after desk, card last, 0-2 replays of 1.5-8 s from the tile's real footage, 0-3 broll
  scenes, never first). A plan without scenes plays the classic order, rendered pixel-identical to before.
- Illustrative B-roll (Nathan 2026-10-12, on the approved stolen-car revision: *"use relevant, licensed B-roll timed
  to what the narrator is describing when the existing picture would linger too long. Choose timing for each story;
  16 seconds is specific to this video. Label illustrative footage appropriately."*): a `broll` intro scene shows one
  asset from `config/broll_library.json`, which lists each file (kept on D:, not in the repo) with what it shows, its
  source, creator and licence. Use it when the picture would otherwise hold one still for more than about 6 s while
  the narration describes something the hearing's footage cannot show, start it on the word it illustrates, and
  choose its timing for that story. It always carries the ILLUSTRATIVE IMAGERY label, is never presented as footage of
  the case, and is left out when the footage or a paper already carries the moment.
- The parts join with overlaps (2026-10-12, Nathan on the before/after: *"okay and yeah it looks better"*;
  `tools/house_joins.py`, config `house.joins`): the sting starts 0.3 s before the cold open ends (0.2 s dissolve),
  the narration enters 1.95 s into the sting with its sentence-end pauses tightened to 0.28 s and leads the intro's
  picture by 1.04 s (0.3 s dissolve; no fade to black), Boyd's first word comes 0.38 s after the narration's last
  and the card dissolves into the hearing 0.25 s after it (0.3 s). A caption line whose first word is under a
  cold-open cut starts at the cut. The timeline's part spans overlap at the joins. `house.joins: concat` restores
  the plain concat and the old intro exactly.
- Body moves (2026-10-03, from the liked B sample): `punches` (fast 12 % punch-in, 0.8-6 s, 0-4, never on a
  push-in), `replays` (the moment again right after it plays: rewind, then the moment tagged REPLAY, spliced into
  the finished body with its captions; 2-8 s, 0-2, 10 s apart, never across a cut), and a banner `style: "slam"`
  (<= 16 characters, pops in beside the face with a heavier boom). Name tags fit a short first shot (>= 2.4 s)
  instead of waiting for a long one.
- The watch-back's judge is a different model from the planner (`analysis.watch_backend` / `watch_model`, Codex
  gpt-6.1-sol on Nathan's ChatGPT login); WATCH.json names the judge, and a failed judge falls back to the main
  backend, said so. With model vision disabled (Nathan 2026-10-14) the watch-back records `not_reviewed`: the
  visual review stays pending; it is neither a pass nor a reason to revise.
- Story first: a clear source opening -> understandable stakes -> build -> climax -> resolution. Dialogue may
  supply the context; a narrated intro is optional. Every overlay serves a beat;
  no decoration. Nathan: *"dont just add stuff, rememeber youre telling a story with your editing"*.
- Real court: the hearing plays in order; only silences over 1 s are trimmed (renderer does this). Whole off-story
  stretches (plea admonishments, waivers, scheduling, other cases) may be left out by choosing `edit`.
- Both in view (Nathan 2026-10-12: *"i dont like how you switch it back and fourth you could do it once if it makes
  sense but then they should always be in view at the same time"*): the body is the two-shot whoever speaks
  (`shot_default: "both"`); at most ONE full-screen single shot (react or boyd_shots) per segment, where it makes
  sense (an overlay sits on that face, or one person holds the floor). `house_plan.py` turns any extra into a two-shot
  (`--normalise-shots` applies it to a written plan, no brain call). Measured black tiles still show the other person.
- Two-shot sides follow Boyd's camera (2026-10-12: *"when judge boyds camera is facing the other way then put her on
  the other side it just depends what court room she was in"*): `tools/house_facing.py` measures her head turn per
  hearing (PREP.json `facing`, plan `sides`); facing screen-right she sits LEFT, facing screen-left she sits RIGHT; his
  facing decides only when hers is unclear; neither clear: defendant LEFT, Boyd RIGHT. No arrows. No chapter cards.
  TTT colours.
- Facts: every fact on screen (intro lines, pop-up definitions of what happened, banners) is said in the hearing or
  in a record; `intro.sources` maps each fact to transcript seconds. Charges/priors never guessed.
- Names: no defendant or third-party names in caption text or on screen, EXCEPT the intro tag and the narration.
  `house_prep` reads the name the court states on the record ("State v.", "are you ...", "state your name for the
  record") and the age the person gives; `records.confirm_defendant` checks it against the Bexar jail search (one
  person, that age, a recent booking on the hearing's charge breaks a common-name tie; DOB never kept). A match sets
  `intro.name`, `intro.age`, `intro.name_verified` and `intro.name_record {"name", "source"}`; the tag then shows
  the name and age (Nathan 2026-10-01: *"you should always put their name and age"*) and the narration says the
  verified first + last name in its first sentence and no other name (2026-10-04: *"the voice should always say the
  persons actual name"*). No match: the tag says THE DEFENDANT, the narration says "a man" / "a woman", and the plan
  carries REVIEW-REQUIRED. The checks block a verified name without its record or one that differs from it. Titles
  and thumbnails never carry names.
- Mutes (SAFETY_RULES R3, 2026-10-12): every `safety.mute_spans` pair the scorer logged for the stream (all cases in
  `work/<vid>/scored.json`) that plays in the edit is silenced in the body audio at the finish, widened to the whole
  of any word it cuts into; captions and report pages show no word from inside it, and no caption line stays up
  across it. The cold open and replays are cut from that body, so they are muted too. `PLAN_REVIEW.txt` lists the
  spans (MUTED), and `<final>.timeline.json` records where they sit in the video (`mutes`). A plan whose stream has
  no scored.json does not render.
- Pop-ups sit beside whoever is on screen: a term the judge explains in general (a repeater count, priors) must not
  read as a fact about this defendant unless the hearing says it applies to him (jumpsuit 2026-09-30: REPEATER COUNT
  beside his face implied priors; Boyd said she did not know the facts of his case).
- The intro card states the stake with the hearing's force: a maximum stays "UP TO N", a warning stays conditional
  ("IF HE ..."). No fixed lead-in (the old hard-coded "FACING" turned a warning into a fact).
- Captions: large-v3 with case context; compare every line with the original audio. Context may flag a suspected
  error but does not prove replacement words. Keep correction/source provenance; truly unintelligible remains
  "[inaudible]"/"[unclear]", never a guessed quote. A text-model or confidence check is not listening approval.
- Profanity: stays in audio, censored in all text.
- Length: story decides length, up to 20 minutes. No eight-minute floor or padding. `boyd house --stage render` prints a LENGTH note when the **[SUPERSEDED 2026-11-02 by docs/WHAT_WORKS.md: long-forms 5-8 min, cap 8:30]**
  finished file is outside `output.longform.min_duration_s` / `max_duration_s` (2026-10-04: the pizza sequel
  rendered 5:24 and nothing said so). A note, not a refusal: an entertaining short hearing can still be the pick.

## Schema (times are SOURCE seconds unless noted)

```json
{
  "case": "3S7qk31dXdU:1",
  "source": "work/<vid>/<section>.mp4",          // repo-relative section file
  "offset": 0.0,                                  // source seconds at t=0 of the section file
  "speakers_words": "out/review/<case>_short_only/speakers_words.json",
  "tiles": {"boyd": [x, y, w, h], "defendant": [x, y, w, h]},   // 1280x720 source px, ~16:9, clear of Zoom labels/borders
  "face_priors": {"boyd": [cx, cy, w], "defendant": [cx, cy, w]},  // in the tile's own 1920x1080 frame
  "face_x_limits": {"defendant": [x0, x1]},       // optional: ignore faces outside (e.g. the lawyer beside them)
  "span": [s0, s1],                               // transcribed + tracked span (covers edit and cold open)
  "edit": [e0, e1],                               // story start / end
  "cold_open": [c0, c1],                          // the hook, a complete line or two, 3-10 s
  "react": [[a, b, "why"]],                       // full screen on the defendant; with boyd_shots at most ONE per segment
  "two_shots": [[a, b, "why"]],                   // sliding split, both faces (the body default; marks a moment)
  "shot_default": "both",                         // "speaker" = the old cut to whoever talks
  "sides": {"left": "defendant", "right": "boyd"},// measured by tools/house_facing.py (Boyd looks toward him)
  "boyd_shots": [[a, b, "why"]],                  // optional, by hand: Boyd full screen whoever speaks (a lawyer off
                                                  //   camera, an empty podium); no quick-answer two-shot inside
  "trim_edge_db": -50.0,                          // new plans: cut edges move out of audio above this (tools/house_trim.py)
  "speakers_words_range": [a, b],                 // what speakers_words.json covers; outside it every word is "Boyd"
  "defendant_off": [[a, b]],                      // measured by prep: his tile black -> Boyd full screen, no two-shot
  "pushes": [[a, b, "why"]],                      // slow 8 % push-ins on a full-screen face, 0-3, no overlap
  "punches": [[a, b, "why"]],                     // fast 12 % punch-ins, 0-4, never on a push
  "replays": [[a, b, "why"]],                     // rewind + the moment again, spliced after it, 0-2
                                                  //   (plans before 2026-10-03 carry one "push": [a, b]; still read)
  "defendant_leaves": 1234.5,                     // null if they never leave frame
  "boyd_off": [[a, b]], "fullcam": [a, b],        // measured by prep: Boyd tile black / Zoom full court camera
  "pages": [{"on": a, "off": b, "spans": [[a, b]], "title": "PROBATION REPORT", "subtitle": "As read by the Court"}],
  "overlays": [
    {"kind": "tag", "at": null, "dur": 3.4, "payload": ["boyd", "JUDGE STEPHANIE BOYD", "187TH DISTRICT COURT"]},
    {"kind": "tag", "at": null, "dur": 3.0, "payload": ["defendant", "THE DEFENDANT", "<plain fact line>"]},
    {"kind": "brackets", "at": t, "dur": 3.0, "payload": ["defendant", "<SHORT LABEL>"]},
    {"kind": "popup", "at": t, "dur": 5.0, "payload": ["<LEGAL TERM>", "<line 1, <=38 chars>", "<line 2, <=38 chars>"]},
    {"kind": "banner", "at": t, "dur": 4.0, "payload": ["<STAKES LINE>"]}
  ],
  "caption_fixes": [[a, b, "what was actually said"]],
  "names_masked": {"Surname": "", "Firstname": "[his name]"},
  "word_fixes": {"heard": "said"},
  "context_prompt": "<court, charge terms, program names for whisper>",
  "intro": {
    "date": "JULY 18, 2023", "name": "", "name_verified": false,
    "record_sheet": {"deed": "<what the record says they did, to whom - source>", "history": "", "turn": "", "today": "", "stakes": "<what it could cost, tied to the deed - source>", "human": "", "cold_open_says": "", "first_line": ""},
    "vo_script": "<written from record_sheet by the one narration brief, src/boydclips/narration_brief.py; its lint must pass before a voice take>",
    "beats": {"freeze": "<word>", "desk": "<word>", "paper": "<word>", "hl1": "<word>", "hl2": "<word>", "card": "<word>"},
    "file_lines": [[null, "187TH DISTRICT COURT"], ["key", "LINE TO CIRCLE"]], "circle": "key",
    "paper_title": "<record title>", "paper_lines": [[null, "AS READ IN COURT:"], ["z1", "..."], ["z2", "..."], ["c1", "..."], ["c2", "..."]],
    "note": "<sticky note, 2 short lines>", "card": ["<lead-in>", "<BIG LINE>", "<line under it>"],  // 3 lines, this case's words
    "bg_span": [a, b], "still_def": t, "still_boyd": t,
    "sources": {"<fact>": "<transcript seconds or record id>"}
  }
}
```

Renderer constraints the planner must respect (measured on the builds):
- Overlays: tag/brackets appear only while their person is on screen; the solver places everything clear of faces,
  the subtitle band, the watermark and the two-shot divider, and drops (prints `PLACEMENT FAIL`) what cannot fit.
  Fix a failure by moving `at`/`dur` off a slide or a report page, never by forcing a position.
- A pop-up must not overlap a report page (`in_report` pad 0.6 s) - trimmed silences stretch source time.
- A pop-up or banner ends with the shot it opens on (the solver shortens it; under 2 s left = PLACEMENT FAIL).
- Brackets need a steady face: not during a slide, not while the defendant walks or leans into camera; brackets over
  a stretch where the person is never on screen are dropped (PLACEMENT FAIL).
- A missing `words_large.json`, a PREP.json whose words step is not ok, a brand asset (sting, logo, any sound
  effect), or layers made from another version of the plan stop the render - nothing renders around a gap.
- `beats` words must appear in the narration exactly once (the intro keys visual beats to their first occurrence).
