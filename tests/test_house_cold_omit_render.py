"""house_longform with plan cold_open_omit: the cold open is still taken from the rendered body (cold span in), and
the final body is shorter by the omitted span. Old plans (no cold_open_omit) are unchanged. Reads an existing house
folder's inputs (copied to tmp, never written); skipped when that folder is absent. No renders: the `plan` stage."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MOTHER = ROOT / "out" / "review" / "2023-02-27_lp5dYPkvM3U_9397_house"
NEED = ["EDIT_PLAN.json", "PREP.json", "PICTURE.json", "PLAN_INPUTS.json", "track.npz", "words_large.json",
        "vo_words.json", "TILECACHE.json"]
pytestmark = pytest.mark.skipif(not all((MOTHER / n).exists() for n in NEED), reason="house folder not on disk")


def _stage(tmp, name, plan):
    d = tmp / name
    d.mkdir()
    for n in NEED[1:]:
        shutil.copy2(MOTHER / n, d / n)
    if (MOTHER / "fonts").is_dir():
        shutil.copytree(MOTHER / "fonts", d / "fonts")
    (d / "EDIT_PLAN.json").write_text(json.dumps(plan), encoding="utf-8")
    # run via -c: conftest refuses a direct house_longform.py launch (it renders for minutes); the plan stage does not
    code = ("import runpy,sys; sys.argv=['house_longform.py','plan','--plan',sys.argv[1]]; "
            f"runpy.run_path({str(ROOT / 'tools' / 'house_longform.py')!r}, run_name='__main__')")
    r = subprocess.run([sys.executable, "-c", code, str(d / "EDIT_PLAN.json")], cwd=str(ROOT), capture_output=True,
                       text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-800:]
    nums = re.findall(r"np\.float64\(([\d.]+)\)", r.stdout.split("cold open pieces")[1])
    body = re.search(r"rendered body ([\d.]+) s, final body ([\d.]+) s", r.stdout)
    first = re.search(r"^\s*(\d+(?:\.\d+)?) s, \d+ segments", r.stdout, re.M)   # what run_chunks splits into chunks
    return float(nums[0]), float(nums[1]), float(body[1]), float(body[2]), float(first[1])


def test_cold_open_keeps_its_length_and_the_body_loses_the_span(tmp_path):
    plan = json.loads((MOTHER / "EDIT_PLAN.json").read_text(encoding="utf-8"))
    a, b = plan["cold_open"]
    old = _stage(tmp_path, "old", plan)
    new_plan = json.loads(json.dumps(plan))
    new_plan["cuts"] = sorted(new_plan.get("cuts", []) + [[a, b, "cold open not replayed (Nathan 2026-10-10)"]])
    new_plan["cold_open_omit"] = [a, b]
    new = _stage(tmp_path, "new", new_plan)
    assert old[1] - old[0] > 5.0                              # the cold open is seconds long, not ~0
    assert new[:2] == pytest.approx(old[:2])                  # same cold open as before
    assert old[2] == pytest.approx(old[3])                    # old plan: rendered body == final body
    assert new[2] == pytest.approx(old[2]) and new[3] < new[2] - 0.8 * (new[1] - new[0])


def test_omit_span_missing_from_cuts_is_added_by_the_renderer(tmp_path):
    """Games revise render 2 (2026-10-10): a hand-edited plan kept cold_open_omit but lost its covering cut, so the
    finish died with 'removes nothing from the body' after the whole body was rendered. The renderer now adds the cut."""
    plan = json.loads((MOTHER / "EDIT_PLAN.json").read_text(encoding="utf-8"))
    a, b = plan["cold_open"]
    with_cut = json.loads(json.dumps(plan))
    with_cut["cuts"] = sorted(with_cut.get("cuts", []) + [[a, b, "cold open not replayed"]])
    with_cut["cold_open_omit"] = [a, b]
    no_cut = json.loads(json.dumps(plan))
    no_cut["cold_open_omit"] = [a, b]                         # same omit, no covering cut
    assert _stage(tmp_path, "no_cut", no_cut) == pytest.approx(_stage(tmp_path, "with_cut", with_cut))


def test_chunk_duration_is_the_rendered_body_not_the_final_one(tmp_path):
    """Games revise render 3 (2026-10-10): the plan stage's duration line gave run_chunks the FINAL body, so the chunks
    ended omit-span-seconds short of the rendered video and the finish's length check failed."""
    plan = json.loads((MOTHER / "EDIT_PLAN.json").read_text(encoding="utf-8"))
    a, b = plan["cold_open"]
    plan["cuts"] = sorted(plan.get("cuts", []) + [[a, b, "cold open not replayed"]])
    plan["cold_open_omit"] = [a, b]
    r = _stage(tmp_path, "omit", plan)
    assert r[3] < r[2] - 1.0 and r[4] == pytest.approx(r[2], abs=0.06)
