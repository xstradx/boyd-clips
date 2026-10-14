"""tools/house_arc.py: the arc stitcher refuses stale or other-person parts, never marks the ruling with a chapter,
and lands every part at -14 LUFS with clean joins (measured on a small synthetic render)."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import house_arc as ha  # noqa: E402

FFMPEG = subprocess.run(["ffmpeg", "-version"], capture_output=True).returncode == 0
needs_ffmpeg = pytest.mark.skipif(not FFMPEG, reason="ffmpeg not on PATH")


def _seg(dirp: Path, name: str, color: str, freq: int, vol_db: float, records: dict | None,
         cold_s=10.0, body_s=14.0) -> Path:
    """A fake house render: cold_open (a flat colour) then body (test pattern), a tone at vol_db, its plan, words,
    timeline (stamped like house_longform.py) and optional RECORDS.json."""
    d = dirp / name
    d.mkdir()
    out = d / "house_longform.mp4"
    tot = cold_s + body_s
    subprocess.run(["ffmpeg", "-v", "error", "-y",
                    "-f", "lavfi", "-i", f"color=c={color}:s=320x180:r=30:d={cold_s}",
                    "-f", "lavfi", "-i", f"testsrc2=s=320x180:r=30:d={body_s}",
                    "-f", "lavfi", "-i", f"sine=f={freq}:d={tot}:sample_rate=48000",
                    "-filter_complex", f"[0:v][1:v]concat=n=2:v=1:a=0[v];[2:a]volume={vol_db}dB,aformat=channel_layouts=stereo[a]",
                    "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", str(out)], check=True)
    plan = d / "EDIT_PLAN.json"
    plan.write_text(json.dumps({"case": name}), encoding="utf-8")
    (d / "words_large.json").write_text("[]", encoding="utf-8")
    if records:
        (d / "RECORDS.json").write_text(json.dumps(records), encoding="utf-8")
    h = hashlib.sha256(plan.read_bytes())
    h.update((d / "words_large.json").read_bytes())
    dur = ha.probe(out)["dur"]
    tl = {"final": str(out), "plan_sha256": h.hexdigest(), "total_s": round(dur, 3),
          "parts": {"cold_open": [0.0, cold_s], "body": [cold_s, round(dur, 3)]},
          "body_src": [[i * 0.5, 1000 + i * 0.5] for i in range(int(body_s * 2))]}
    out.with_name(out.name + ".timeline.json").write_text(json.dumps(tl), encoding="utf-8")
    return out


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    if not FFMPEG:
        pytest.skip("ffmpeg not on PATH")
    d = tmp_path_factory.mktemp("arc")
    henson = {"so": "SO# 1150025", "cause_numbers": ["2022 CR 5859"]}
    a = _seg(d, "a", "blue", 440, -6.0, henson)                 # about -28 LUFS
    b = _seg(d, "b", "green", 660, 12.0, {"so": "1150025", "cause_numbers": ["2024 CR 009236 W"]})   # about -10
    other = _seg(d, "other", "red", 550, -10.0, {"so": "1164820"})
    noid = _seg(d, "noid", "gray", 330, -10.0, None)
    card = d / "card.mp4"                     # a card clip: own audio, no handles either side
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=2.5",
                    "-f", "lavfi", "-i", "sine=f=880:d=2.5:sample_rate=48000", "-af", "volume=-12dB",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2",
                    str(card)], check=True)
    return {"dir": d, "a": a, "b": b, "other": other, "noid": noid, "card": card}


def _arc(m, parts, name="arc.json", **kw):
    p = m["dir"] / name
    p.write_text(json.dumps(dict({"parts": parts, "out": str(m["dir"] / (name + ".mp4"))}, **kw)), encoding="utf-8")
    return p


def test_cause_and_so_normalise():
    assert ha._norm_cause("2024 CR 009236 W") == ha._norm_cause("2024CR9236W")
    assert ha._norm_so("SO# 1150025") == "1150025"
    a = ha.read_identity({"so": "1150025"}, "x")
    assert ha.same_person(a, ha.read_identity({"so": "SO#1150025"}, "y"))[0]
    assert not ha.same_person(a, ha.read_identity({"so": "1164820"}, "y"))[0]
    c = ha.read_identity({"cause_numbers": ["2022 CR 5859"]}, "x")
    assert ha.same_person(c, ha.read_identity({"cause_numbers": ["2022CR005859", "2024 CR 1"]}, "y"))[0]


def test_same_person_arc_passes_check(media):
    arc = _arc(media, [{"id": "c", "render": str(media["a"]), "slice": "cold_open"},
                       {"id": "x", "render": str(media["a"]), "chapter": "First"},
                       {"id": "y", "render": str(media["b"]), "chapter": "Second"}])
    A = ha.load_arc(arc)
    assert [r["id"] for r in A["parts"]] == ["c", "x", "y"]
    assert A["identity"]["so"] == "1150025"


def test_stale_stamp_refused(media, tmp_path):
    a = media["a"]
    plan = a.with_name("EDIT_PLAN.json")
    keep = plan.read_bytes()
    try:
        plan.write_text(json.dumps({"case": "a", "edited": "after the render"}), encoding="utf-8")
        arc = _arc(media, [{"id": "x", "render": str(a)}], "stale.json")
        with pytest.raises(ha.Refused, match="STALE"):
            ha.load_arc(arc)
    finally:
        plan.write_bytes(keep)
    ha.load_arc(arc)                           # restored plan -> fresh again


def test_records_edited_after_render_refused(media):
    a = media["a"]
    rec = a.with_name("RECORDS.json")
    keep = rec.read_bytes()
    arc = _arc(media, [{"id": "x", "render": str(a)}], "records_stale.json")
    try:
        import os
        import time as _t
        rec.write_text(json.dumps({"so": "1150025", "cause_numbers": ["2022 CR 5859"], "age": 20}), encoding="utf-8")
        later = a.stat().st_mtime + 60
        os.utime(rec, (later, later))
        with pytest.raises(ha.Refused, match="RECORDS.json was edited after"):
            ha.load_arc(arc)
        # a render whose timeline stamps the records' sha is judged by the sha, not the clock
        tlp = a.with_name(a.name + ".timeline.json")
        tl = json.loads(tlp.read_text(encoding="utf-8"))
        tl["records_sha256"] = hashlib.sha256(rec.read_bytes()).hexdigest()
        tlp.write_text(json.dumps(tl), encoding="utf-8")
        ha.load_arc(arc)
        rec.write_text(json.dumps({"so": "1150025", "cause_numbers": ["2022 CR 5859"], "age": 21}), encoding="utf-8")
        with pytest.raises(ha.Refused, match="changed after"):
            ha.load_arc(arc)
        tl.pop("records_sha256")
        tlp.write_text(json.dumps(tl), encoding="utf-8")
    finally:
        rec.write_bytes(keep)
        old = a.stat().st_mtime - 60
        os.utime(rec, (old, old))
    ha.load_arc(arc)


def test_timeline_of_another_render_refused(media):
    a = media["a"]
    tl = a.with_name(a.name + ".timeline.json")
    other = json.loads(tl.read_text(encoding="utf-8"))
    other["total_s"] += 3.0
    bad = media["dir"] / "other_render.timeline.json"
    bad.write_text(json.dumps(other), encoding="utf-8")
    arc = _arc(media, [{"id": "x", "render": str(a), "timeline": str(bad)}], "otherrender.json")
    with pytest.raises(ha.Refused, match="another render"):
        ha.load_arc(arc)


def test_unstamped_render_refused(media):
    arc = _arc(media, [{"id": "x", "render": str(media["card"])}], "unstamped.json")
    with pytest.raises(ha.Refused, match="no timeline"):
        ha.load_arc(arc)


def test_different_person_refused(media):
    arc = _arc(media, [{"id": "x", "render": str(media["a"])}, {"id": "y", "render": str(media["other"])}], "other.json")
    with pytest.raises(ha.Refused, match="different person"):
        ha.load_arc(arc)


def test_missing_identity_refused_and_override_is_recorded(media):
    arc = _arc(media, [{"id": "x", "render": str(media["a"])}, {"id": "y", "render": str(media["noid"])}], "noid.json")
    with pytest.raises(ha.Refused, match="no records-verified identity"):
        ha.load_arc(arc)
    A = ha.load_arc(arc, allow_mismatch="test")
    assert A["identity_override"] == "test" and A["identity_problems"]


def test_arc_identity_must_match_every_part(media):
    arc = _arc(media, [{"id": "x", "render": str(media["a"])}], "arcid.json", identity={"so": "1164820"})
    with pytest.raises(ha.Refused, match="different person"):
        ha.load_arc(arc)


def test_card_sidecar_stamp(media, tmp_path):
    src = media["dir"] / "card_source.txt"
    src.write_text("JUMP CARD v1", encoding="utf-8")
    side = media["card"].with_name(media["card"].name + ".stamp.json")
    side.write_text(json.dumps({"inputs": {str(src): hashlib.sha256(src.read_bytes()).hexdigest()}}), encoding="utf-8")
    try:
        arc = _arc(media, [{"id": "x", "render": str(media["a"])}, {"id": "c", "kind": "card", "file": str(media["card"])}],
                   "card.json")
        ha.load_arc(arc)
        src.write_text("JUMP CARD v2", encoding="utf-8")
        with pytest.raises(ha.Refused, match="STALE"):
            ha.load_arc(arc)
    finally:
        side.unlink()


def _parts(*spans):
    return [{"id": f"p{i}", "out_in": a, "out_out": b, "chapter": c, "ruling": r} for i, (a, b, c, r) in enumerate(spans)]


def test_chapters_from_jump_points():
    ch = ha.compute_chapters(_parts((0, 30, None, False), (30, 95.6, "Sept. 2022", False), (95.6, 300, "Oct. 2024", False),
                                    (300, 400, None, True)), "Cold open")
    assert [(c["ts"], c["title"]) for c in ch["list"]] == [("0:00", "Cold open"), ("0:30", "Sept. 2022"),
                                                            ("1:36", "Oct. 2024")]
    assert all(abs(c["t"] - c["t_exact"]) <= 0.5 for c in ch["list"])   # the plan's "within 0.5 s of the timeline"
    assert ch["youtube_valid"]


def test_chapter_never_marks_the_ruling():
    with pytest.raises(ha.Refused, match="names the ruling"):
        ha.compute_chapters(_parts((0, 30, None, False), (30, 90, "A", False), (90, 200, "Her decision", False)), None)
    with pytest.raises(ha.Refused, match="sits on the ruling"):
        ha.compute_chapters(_parts((0, 30, None, False), (30, 90, "A", False), (90, 200, "Dec. 2024", True)), None)
    with pytest.raises(ha.Refused, match="sits on the ruling"):   # a jump card 5 s before the ruling marks it too
        ha.compute_chapters(_parts((0, 30, None, False), (30, 90, "A", False), (90, 95, "Dec. 2024", False),
                                   (95, 200, None, True)), None)


def test_chapter_rules():
    with pytest.raises(ha.Refused, match="under 10 s"):
        ha.compute_chapters(_parts((0, 30, None, False), (30, 35, "A", False), (35, 200, "B", False)), None)
    ch = ha.compute_chapters(_parts((0, 30, None, False), (30, 200, "A", False)), None)
    assert not ch["youtube_valid"] and "3" in ch["note"]


def test_body_to_time_skips_cut_source():
    body_src = [[0.0, 100.0], [0.5, 100.5], [1.0, 101.0], [1.5, 120.0], [2.0, 120.5], [2.5, 121.0]]
    t0, t1 = ha.body_to_time(body_src, 100.2, 120.7)
    assert abs(t0 - 0.2) < 1e-6 and abs(t1 - 2.2) < 1e-6
    t0, _ = ha.body_to_time(body_src, 110.0, 121.0)     # 110 was cut: starts where the kept source resumes
    assert abs(t0 - 1.5) < 1e-6
    with pytest.raises(ha.Refused):
        ha.body_to_time(body_src, 200.0, 210.0)


@needs_ffmpeg
def test_render_levels_joins_and_chapters(media):
    """-28, -10 and -33 LUFS parts all land at -14 +-1 LUFS; no join steps over 1.5 LU; no black frame
    at a join; the file is exactly the parts' frames; chapters.txt lists the jump points."""
    out = media["dir"] / "stitched.mp4"
    arc = _arc(media, [{"id": "c", "render": str(media["a"]), "slice": "cold_open"},
                       {"id": "x", "render": str(media["a"]), "range": [0, 12], "chapter": "First hearing"},
                       {"id": "k", "kind": "card", "file": str(media["card"])},
                       {"id": "y", "render": str(media["b"]), "chapter": "Second hearing"}],
               "render.json", x264_preset="ultrafast", crossfade_s=0.3)
    rec = ha.stitch(arc, out, log=lambda *a: None)
    assert rec["final_sha256"] == ha.sha256_file(out)
    assert json.loads(out.with_name(out.name + ".timeline.json").read_text())["final_sha256"] == rec["final_sha256"]
    for source in (media["a"], media["b"], media["card"], media["a"].parent / "EDIT_PLAN.json",
                   media["a"].parent / "words_large.json", media["a"].parent / "RECORDS.json",
                   media["a"].with_name(media["a"].name + ".timeline.json")):
        assert rec["source_sha256"][str(source.resolve())] == ha.sha256_file(source)
    m = rec["measured"]
    assert m["duration_ok"], m
    for p in m["parts"]:
        assert abs(p["lufs"] - (-14.0)) <= 1.0, p
    for j in m["joins"]:
        assert not j["black_frames"], j
        assert j["jump_lu"] is None or abs(j["jump_lu"]) <= 1.5, j
    assert sum(p["frames"] for p in rec["parts"]) == round(m["duration_s"] * 30)
    txt = Path(rec["chapters_txt"]).read_text(encoding="utf-8").splitlines()
    assert txt[0].startswith("0:00 ") and any("First hearing" in x for x in txt) and any("Second hearing" in x for x in txt)
    # the cold open ends on the real picture cut (10 s of blue = 300 frames), not a frame early or late
    assert rec["parts"][0]["frames"] == 300


@needs_ffmpeg
def test_silent_card_needs_audio(media):
    """A silent card mid-video is dead air: measured as a failed part. Given the hearing's own audio and the next
    part's level, it passes, and the frames either side of every join are the source frames."""
    silent = media["dir"] / "silent_card.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=2.5",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(silent)], check=True)
    base = [{"id": "x", "render": str(media["a"]), "range": [0, 12]},
            {"id": "k", "kind": "card", "file": str(silent)},
            {"id": "y", "render": str(media["b"])}]
    arc = _arc(media, base, "silent.json", x264_preset="ultrafast")
    rec = ha.stitch(arc, media["dir"] / "silent.mp4", log=lambda *a: None)
    k = next(p for p in rec["measured"]["parts"] if p["id"] == "k")
    assert not k["ok"] and k["silent_mid_video"]
    base[1] = dict(base[1], audio={"file": str(media["b"]), "start": 10.0}, level="match_next")
    arc = _arc(media, base, "silent_fixed.json", x264_preset="ultrafast")
    rec = ha.stitch(arc, media["dir"] / "silent_fixed.mp4", log=lambda *a: None)
    m = rec["measured"]
    assert m["all_parts_ok"] and m["all_joins_ok"], m
    assert all(j["frames_within_tolerance"] and j["frames_exact"] is None
               and not j["black_made_by_join"] for j in m["joins"])


def test_chapter_inside_a_part_and_ruling_span():
    body_src = [[i * 0.5, 9000 + i * 0.5] for i in range(400)]          # a 200 s body, source 9000-9200
    parts = [{"id": "c", "out_in": 0, "out_out": 30, "chapter": None, "ruling": False, "spec": {}},
             {"id": "s2", "out_in": 30, "out_out": 230, "chapter": "Two years later", "lo": 50.0, "body0": 50.0,
              "body_src": body_src, "ruling": [9150.0, 9160.0],
              "spec": {"chapters": [{"src": 9040.0, "title": "His mother takes the stand"}]}}]
    ch = ha.compute_chapters(parts, "Cold open")
    assert [(c["ts"], c["title"]) for c in ch["list"]] == [("0:00", "Cold open"), ("0:30", "Two years later"),
                                                            ("1:10", "His mother takes the stand")]
    parts[1]["spec"]["chapters"].append({"src": 9145.0, "title": "Back in court"})     # 5 s before the ruling
    with pytest.raises(ha.Refused, match="sits on the ruling"):
        ha.compute_chapters(parts, "Cold open")


@needs_ffmpeg
def test_source_with_a_missing_frame_keeps_its_timing(tmp_path):
    """The games render lacks one frame timestamp (13.53 s). Slices after such a gap must show the source at the
    right time, not a frame late: frame k of a part is the source at lo + k/30."""
    src = tmp_path / "gap.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "nullsrc=s=64x36:r=30:d=4",
                    "-f", "lavfi", "-i", "sine=f=440:d=4:sample_rate=48000",
                    "-vf", r"geq=lum='N*2':cb=128:cr=128,select='not(eq(n\,45))'", "-fps_mode", "passthrough",
                    "-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2", str(src)],
                   check=True)
    lum = [float(x.mean()) for x in ha.gray_frames(src, 60, 3)]
    assert abs(lum[0] - 120) < 3 and abs(lum[1] - 122) < 3          # time 2.0 s shows frame 60, not 61
    out = tmp_path / "o.mp4"
    arc = tmp_path / "a.json"
    arc.write_text(json.dumps({"parts": [{"id": "p", "kind": "clip", "file": str(src), "range": [2.0, 3.0]},
                                         {"id": "q", "kind": "clip", "file": str(src), "range": [0.5, 1.0]}],
                               "x264_preset": "ultrafast"}), encoding="utf-8")
    rec = ha.stitch(arc, out, log=lambda *a: None)
    got = [float(x.mean()) for x in ha.gray_frames(out, 0, 2)]
    assert abs(got[0] - 120) < 4, got
    assert rec["measured"]["joins"][0]["frames_within_tolerance"]


@needs_ffmpeg
def test_join_checker_catches_black_frames_and_a_level_jump(media):
    """Control for the measurement itself: the same stitched file with three black frames and +6 dB after a join
    must fail that join (black made by the join, frames not the source's, a step over 1.5 LU)."""
    arc = _arc(media, [{"id": "x", "render": str(media["a"]), "range": [0, 12]},
                       {"id": "y", "render": str(media["b"])}], "control.json", x264_preset="ultrafast")
    good = media["dir"] / "control.mp4"
    rec = ha.stitch(arc, good, log=lambda *a: None)
    assert rec["measured"]["all_joins_ok"]
    J = rec["measured"]["joins"][0]["at"]
    bad = media["dir"] / "control_bad.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(good),
                    "-vf", f"drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,{J - 0.04:.3f},{J + 0.05:.3f})'",
                    "-af", f"volume=volume=6dB:enable='gte(t,{J:.3f})'", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", str(bad)], check=True)
    A = ha.load_arc(arc)
    m = ha.measure_final(bad, A)
    j = m["joins"][0]
    assert not j["ok"] and j["black_made_by_join"] and not j["frames_exact"] and abs(j["jump_lu"]) > 1.5, j
