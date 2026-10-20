# -*- coding: utf-8 -*-
"""Run every selftest in the repo. One command that proves the checkers work.

Nathan, 2026-08-31: *"Okay but are you gonna make sure it never happens again"*.

This is what stops the GATES rotting - because a gate that has silently
stopped being able to fail is worse than no gate, and nothing was checking that.

2026-09-29: the old local-compositor thumbnail checkers (verify_thumb,
verify_build, thumb_metrics, check_thumb_grade, vs_accepted, check_variants,
check_clutter, thumb_type, thumb_pipeline, library, skin_colour_fix,
floor_measure, check_floor_gates) were archived with the compositor
(archive/2026-09-29-old-packaging/, Nathan: "kill the older version your
version is it"), and the rows for two tools removed earlier that day
(check_thumbnail_text_workflow, verify_producer_brain_batch_v1) were dropped.

2026-09-29 (later): the old manual Short chain's selftests (caption_short,
short_engine, snap_cuts, tighten, pick_window, short_chain, check_short_entry
x2, check_short_pace, gatemode, short_timeline) went with the chain to
archive/2026-09-29-old-short-chain/ (Nathan: "remove any other old bs you
see"). The one Short route is `boyd run` -> payoff_editor -> render_short.

    python tools/selftest_all.py
"""
import os
import subprocess
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

# (label, argv). Order is cheapest-first so a broken environment shows up fast.
SUITE = [
    ("source_selection source/route/caption/crop regression controls", ["tools/check_source_revision.py"]),
    ("tiles          seam / tile detection", ["tools/tiles.py", "--selftest"]),
    ("incidents      multi-angle incident grouping", ["tools/incidents.py", "--selftest"]),
    ("bwc_sync       N-camera audio alignment", ["tools/bwc_sync.py", "--selftest"]),
    ("footage_finder every-POV case finder", ["tools/footage_finder.py", "--selftest"]),
    ("pov_audio      same-recording vs second-camera proof", ["tools/pov_audio.py", "--selftest"]),
    ("axon_clock     burned-in clock read, cross-checked vs audio", ["tools/axon_clock.py", "--selftest"]),
    ("bwc_cut        multi-angle cut plan validation", ["tools/bwc_cut.py", "--selftest"]),
    ("incident_demand drama evidence from other channels' versions", ["tools/incident_demand.py", "--selftest"]),
    ("denver         Drive folder listing + audio stream", ["tools/denver.py", "--selftest"]),
    ("verify_stamp   sync vs the burned-in clock (independent oracle)", ["tools/verify_stamp.py", "--selftest"]),
    ("cutplan        multi-angle edit plan + refusals", ["tools/cutplan.py", "--selftest"]),
    ("shotqual       ranks angles by what is visible", ["tools/shotqual.py", "--selftest"]),
    ("title_grammar  measured title levers + noise", ["tools/title_grammar.py", "--selftest"]),
    ("identity       Boyd recognition, leave-one-out", ["tools/identity.py", "--selftest"]),
    ("expression     measured frame selection", ["tools/expression.py", "--selftest"]),
    ("master_audio   loudness stage", ["tools/master_audio.py", "--selftest"]),
    ("check_registry no orphaned checkers", ["tools/check_registry.py"]),
    # 2026-09-16: the story ledger answers "have we already made this video?".
    # This proves every artifact it claims still exists on disk, so the memory
    # cannot quietly rot into a list of paths that were moved or deleted.
    ("story_ledger   every claimed story artifact still exists", ["tools/story_ledger.py", "verify"]),
    # every checker the rules file names must exist and be on the build path,
    # or the rules file must say it is not (2026-09-01: 14 citations of a
    # script nothing called, two of a file that did not exist)
    ("check_rules_refs rules cite only real, wired checkers", ["tools/check_rules_refs.py"]),
    ("floor_stamp    R40 stale-floor refusal can still fail", ["tools/floor_stamp.py", "--selftest"]),
    ("check_caption  R60 filler / profanity refusal, spelling + title-repeat flags can still fail", ["tools/check_caption.py", "--selftest"]),
    ("check_title    R41 rewritten - his own winners must never be refused and must outscore his five worst", ["tools/check_title.py", "--selftest"]),
    ("case_search    who-posted-it search is recorded, --check can fail (missing / stale)", ["tools/case_search.py", "--selftest"]),
    ("case_search    every case in cases.json has a recorded search (age is gated at build time)", ["tools/case_search.py", "--check", "--all", "--recorded"]),
    ("check_reveal   R34 on the RENDERED .ass: shipped V7 fails, live karaoke build passes, voiced gate can fail", ["tools/check_reveal.py", "--selftest"]),
    # 2026-09-02, "add a 5 second or so clip of the hook ... 'Coming up'": R49.
    # Synthetic render with / without the cold open; without must FAIL, and so
    # must the pre-R49 TORRES_LONGFORM (opens on the sting).
    ("check_coldopen R49 hook + label + fade + sting, measured on the file; no-cold-open control fails", ["tools/check_coldopen.py", "--selftest"]),
    # 2026-09-02, "you have to use observer skill to actually pic actual
    # entertaining banger clips": R50. The digest must rank a synthetic banger
    # hearing 3x over a reset-and-PSI hearing and split every >> turn.
    ("banger_digest R50 entertainment layer on the picker; dull control scores ~0", ["tools/banger_digest.py", "--selftest"]),
    # 2026-09-03: the skill reference published a floor table whose every row was
    # wrong - grain min 23.3 against a real 0.9-1.7, skin chroma MAX 18.6 against a
    # real MIN 19.1. A number in prose cannot be re-measured. The control is that
    # exact shipped table.
    ("check_floor_ref no floor NUMBER is stated as current in prose; the shipped table is the control", ["tools/check_floor_ref.py", "--selftest"]),
    ("check_floor_ref the live skill files state no floor number", ["tools/check_floor_ref.py"]),
    # 2026-10-12: the one long-form narration brief's lint; the rejected Henson v0 narration is the failing control
    ("narration_brief Henson v0 fails every measured flaw, the rewrite passes", ["src/boydclips/narration_brief.py"]),
    # 2026-10-12: body-cam requests only for closed cases the agency cannot lawfully withhold; death, child,
    # in-home, unfinished and fresh jury cases must be refused, and a two-person name match must not draft
    ("bwc_requests  closed-case body-cam picks; denial-risk controls refused", ["src/boydclips/bwc_requests.py"]),
]

PASS_TOKENS = ("SELFTEST_PASS", "VS_ACCEPTED_SELFTEST_OK", "THUMB_GRADE_SELFTEST_OK", "BANGER_DIGEST_SELFTEST_OK", "ENGINE_SELFTEST_PASS", "ALL_OK", "REPRO_OK", "FLOOR_GATES_OK",
               "FLOOR_MEASURE_OK", "CASE_SEARCH_OK", "SHORT_ENTRY_OK", "COLDOPEN_OK")
FAIL_TOKENS = ("SELFTEST_FAIL", "RULES_REFS_FAIL", "FLOOR_GATES_FAIL",
               "FLOOR_MEASURE_STALE", "FLOOR_MEASURE_INCOMPLETE",
               "CASE_SEARCH_MISSING", "CASE_SEARCH_STALE", "CASE_SEARCH_UNKNOWN",
               "SHORT_ENTRY_FAIL", "COLDOPEN_FAIL")


def main():
    results = []
    for label, argv in SUITE:
        path = os.path.join(ROOT, argv[0])
        if not os.path.exists(path):
            # 2026-09-02: a MISSING row was appended and never printed, so the
            # suite said "28/30 pass" with no visible failure. Print it.
            results.append((label, "MISSING", argv[0]))
            print(f"  MISSING {label}")
            print(f"          {argv[0]} does not exist")
            continue
        r = subprocess.run([sys.executable] + argv, cwd=ROOT,
                           capture_output=True, text=True)
        out = (r.stdout or "") + (r.stderr or "")
        # a non-zero exit or a FAIL token is a failure even if a PASS token
        # also appears in the output - the old order looked for PASS first.
        # A token counts only at column 0 (where every verdict line is
        # printed): a selftest's negative control legitimately ECHOES the
        # token it just proved ("  ok   CASE_SEARCH_MISSING ..."), and the
        # 2026-09-01 suite marked case_search FAIL over exactly that echo.
        lines = out.splitlines()
        if r.returncode != 0 or any(ln.startswith(FAIL_TOKENS) for ln in lines):
            verdict = "FAIL"
        else:
            verdict = "PASS"
        tail = ""
        for ln in reversed(out.splitlines()):
            if ln.strip():
                tail = ln.strip()[:88]
                break
        results.append((label, verdict, tail))
        print(f"  {verdict:7} {label}")
        if verdict != "PASS":
            print(f"          {tail}")
    bad = [r for r in results if r[1] != "PASS"]
    print()
    print(f"  {len(results) - len(bad)}/{len(results)} suites pass")
    print("ALL_OK" if not bad else "SELFTEST_FAIL selftest_all")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
