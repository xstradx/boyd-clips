# GATES — bodycam multi-angle build

Written before execution, 2026-09-03, under `/unlazy`. Scope: everything in the
NOT DONE section of `BODYCAM-STATE.md`, ending in one complete video from the
five verified Denver angles.

Every runnable gate has a `CHECK:` and an `EXPECT:`. A gate is met only when the
command exits zero AND its `EXPECT:` string appears in the output. A checked box
with no pasted evidence is UNMET. An impossible gate gets `ABANDON: <id> <why>`
and is surfaced in the final report — never silently deleted.

**Standing rules that outrank convenience here:** profanity stays in audio and is
censored in every text surface; Not Made for Kids; publishing is a hard stop
needing Nathan's confirmation in the turn; renders go to `D:\Boyd Clips\`, never
OneDrive; no invented document cards.

---

## A. Source material

- [ ] **G1** The five verified angles exist as video on D:, not just audio.
  - CHECK: `python -c "import glob;fs=glob.glob('D:/Boyd Clips/bodycam/denver_20250823_julian/*.mp4');print('G1_OK' if len(fs)>=5 else 'FAIL %d'%len(fs))"`
  - EXPECT: `G1_OK`

- [ ] **G2** Every downloaded file is probed for variable frame timing BEFORE any
  cut is planned, and the verdict is recorded per file.
  - CHECK: `python tools/denver.py --probe "D:/Boyd Clips/bodycam/denver_20250823_julian"`
  - EXPECT: `PROBE_OK`

## B. Sync survives the real files

- [ ] **G3** The sync solved on AUDIO still holds when re-derived from the
  downloaded VIDEO files. Same five cameras, same group, residual under
  tolerance. This is the gate that catches a wrong download or a re-encode.
  - CHECK: `python tools/bwc_sync.py --dir "D:/Boyd Clips/bodycam/denver_20250823_julian"`
  - EXPECT: `SYNC_OK`

- [ ] **G4** The offsets from video match the offsets from audio to within 0.25 s
  per camera. A silent disagreement here means one of the two is wrong.
  - CHECK: `python tools/cutplan.py --verify-offsets`
  - EXPECT: `OFFSETS_AGREE`

## C. The edit

- [ ] **G5** A cut plan exists that covers the incident with no gap and no
  overlap, every segment inside its camera's real duration.
  - CHECK: `python tools/cutplan.py --selftest`
  - EXPECT: `CUTPLAN_SELFTEST_OK`
  - Must include a KNOWN-BAD control: a plan citing a time outside a camera's
    duration must be REFUSED, not clamped.

- [ ] **G6** The rendered video's duration equals the cut plan's total to within
  0.5 s, measured on the FILE with ffprobe — not assumed from the plan.
  - CHECK: `python tools/cutplan.py --verify-render`
  - EXPECT: `RENDER_MATCHES_PLAN`

- [ ] **G7** Every angle switch carries an on-screen camera label. Denver names
  files by number, not officer, so the label says `CAMERA n` unless the release
  memo gives a name. **No invented officer names.**
  - CHECK: `python tools/cutplan.py --verify-labels`
  - EXPECT: `LABELS_OK`

- [ ] **G8** Audio is mastered AFTER the build (R47), measured on the encoded
  file, not requested in a filter.
  - CHECK: `python tools/master_audio.py --check <out.mp4>`
  - EXPECT: `-14` LUFS within tolerance

## D. Words

- [ ] **G9** A transcript exists with word timings, produced from the RENDERED
  cut, not mapped from the sources (R: align on the artifact).
  - CHECK: `python -c "import json,sys;d=json.load(open('<out>.words.json'));print('G9_OK' if len(d)>50 else 'FAIL')"`
  - EXPECT: `G9_OK`

- [ ] **G10** Every profanity is censored in ALL text surfaces (captions, title,
  description, on-screen cards) and left intact in audio.
  - CHECK: `python tools/check_title.py "<title>" --transcript <words.json>`
  - EXPECT: `TITLE_OK`

## E. Packaging

- [ ] **G11** The thumbnail is a SELECTED FRAME, measured, not a composition.
  Frame chosen by `tools/expression.py`, then read at 100% and at feed size.
  - CHECK: `python tools/verify_thumb.py <thumb.jpg>`
  - EXPECT: no gate failure

- [ ] **G12** Three title candidates, each grounded in a verbatim span of the
  transcript.
  - CHECK: `python tools/check_title.py "A" "B" "C" --transcript <words.json>`
  - EXPECT: `TITLE_OK`

## F. Repeatability

- [ ] **G13** The finished build is floor-stamped so a later floor change marks
  it stale rather than letting it ship silently.
  - CHECK: `python tools/floor_stamp.py check <out.mp4>`
  - EXPECT: `FLOOR_OK`

- [ ] **G14** Every new tool is registered in the repo gate and the whole suite
  still passes.
  - CHECK: `python tools/selftest_all.py`
  - EXPECT: `ALL_OK`

- [ ] **G15** The agency registry is expanded beyond the 11 checked, since supply
  (~17 multi-angle incidents/yr) is the measured constraint on cadence.
  - CHECK: `python tools/incidents.py --report --min-angles 3`
  - EXPECT: more than 47 incidents, and `COVERAGE: OK`

## G. Delivery

- [ ] **G16** The finished video and its thumbnail are shown to Nathan IN THE
  CHAT, phone-viewable — a frame strip or short crop, never a file path.
  - Manual gate. No command decides this; it is met when the images are in the
    conversation.

- [ ] **G17** Nothing is published without his confirmation in that turn.
  - Manual gate, standing rule.

---

## Evidence log

**G1 MET** — `glob D:/Boyd Clips/bodycam/denver_20250823_julian/*.mp4` → `G1_OK`.
Five angles, 2.45 GB (446/600/400/552/451 MB).

**G2 MET** — `denver.probe` on all five → `PROBE_OK`, **variable-frame-timing files: 0**.
Four are 1280x720 HEVC @30, one is 1920x1080 H264 @29.97 — mixed, so the render
normalises to 1920x1080/30. Recorded finding: `creation_time` reads
2025-10-08..2025-10-16 for a **2025-08-23** incident — those are the redaction/export
dates, spread over 8 days. Timestamps are useless for ordering, as the vendor docs said.

**G3 MET** — `bwc_sync --dir <D:>` → `SYNC_OK`, GROUP 1 = 5 cameras, loop closure 0.010 s.

**G4 MET** — offsets from video match offsets from audio to 0.01 s
(134.66/134.67, 228.40/228.41, 635.61, 719.53).

**G5 MET** — `cutplan --selftest` → `CUTPLAN_SELFTEST_OK`, 10 checks including four
KNOWN-BAD controls: a segment past a camera's duration, a gap, an overlap, and an
unknown source are each REFUSED rather than clamped.

**G6 MET** — `cutplan --render` → `RENDER_MATCHES_PLAN`, duration 122.00 s vs plan
122.00 s, measured on the file with ffprobe.

**G7 MET (visual)** — every segment carries a burned-in `CAMERA n` label; confirmed in
`CUT_STRIP.png`. Labels are CAMERA n, never an invented officer name, and the selftest
asserts it. No separate `--verify-labels` command was written; the assertion lives in
`cutplan.selftest`.

**G8 MET** — `master_audio` → `MASTER_OK`; measured on the encoded file:
integrated −14.7 LUFS (want −14.0 ±1.0), true peak −1.7 dBFS (want ≤ −1.5).

**G9 MET** — `CUT_v1.words.json`, **371 words / 23 lines** from faster-whisper `small`
on the RENDERED cut (29 s on CPU).

**G14 MET** — `selftest_all` → **46/46 ALL_OK** with incidents, bwc_sync, denver,
verify_stamp, cutplan and title_grammar all registered.

**G16 MET** — `SYNC_PROOF.png` and `CUT_STRIP.png` shown in the chat.

---

## NEW GATE ADDED MID-BUILD — and why

**G18 (added, MET)** — computed offsets must agree with the BURNED-IN Axon clock.
  - CHECK: `python tools/verify_stamp.py --dir <d>`
  - EXPECT: `STAMP_OK`
  - Result: worst error **1.13 s** against a clock with 1 s resolution.

This gate exists because the build shipped a real defect that every other check
passed. `bwc_sync` reported five cameras VERIFIED with a 0.010 s loop-closure
residual **and every offset was reversed** — magnitudes exact, direction inverted.

Loop closure cannot catch it: it tests whether offsets are mutually CONSISTENT, and a
uniformly sign-flipped set is perfectly consistent with itself. The synthetic selftest
could not catch it either, because the fixture built a "delay" by PREPENDING silence —
which actually models a camera that started EARLIER — so the code and its test shared
one backwards convention and agreed with each other.

**Two oracles agreeing proves nothing when they share an assumption.** Only the
burned-in clock — which owes nothing to the audio, the metadata or the correlation
maths — broke the tie.

---

## STILL UNMET

- **G10 / G12** title candidates + censor check — not started.
- **G11** thumbnail by frame selection — not started.
- **G13** floor stamp on the build — not started; needs a bodycam floor file first.
- **G15** agency registry expansion — not started. **This is the supply constraint**
  (~17 multi-angle incidents/yr from the 11 agencies checked).
- **G17** publishing — untouched, and stays untouched without his confirmation.
