import ast
import math
import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import house_intro_layout as h

BOX = [790, 350, 600, 690]
STAMP = 7317.133333333333
FRAME_SHA = "a" * 64


def test_reviewed_override_is_tied_to_actual_frame():
    assert h.freeze_frame_time(2.325) == pytest.approx(2.333333333333)
    assert h.reviewed_box({"box": BOX, "source_s": STAMP, "source": "visual review of actual frame", "frame_sha256": FRAME_SHA}, STAMP, frame_sha256=FRAME_SHA) == tuple(BOX)
    with pytest.raises(ValueError, match="stale"):
        h.reviewed_box({"box": BOX, "source_s": STAMP - 1/30, "source": "review"}, STAMP)


@pytest.mark.parametrize("box", [[0,0,0,100],[-1,0,100,100],[1900,0,100,100],[0,1000,100,100],
                                  [0,0,float("nan"),100],[0,0,100,float("inf")],[0,0,True,100],[0,0,100]])
def test_bad_boxes_hold(box):
    with pytest.raises(ValueError):
        h.checked_box(box)


def test_override_requires_source_evidence():
    with pytest.raises(ValueError, match="source note"):
        h.reviewed_box({"box": BOX, "source_s": STAMP}, STAMP)
    assert h.reviewed_box(None, STAMP) is None


def test_masked_forehead_track_is_rejected_but_nearby_control_passes():
    ref = h.prior_box([1010,727,617])
    assert not h.near_reference([658.35,115.67,518.08,563.91], ref)
    assert h.near_reference(BOX, ref)


def test_close_face_does_not_get_a_cropping_zoom():
    assert 1 <= h.zoom_limit(BOX) < 1.02
    assert h.zoom_limit([850,420,200,240]) == 1.55


def test_brackets_follow_actual_box_and_crop_transform():
    bb=h.transformed_brackets([500,300,400,500],1.2,(100,50))
    assert bb == pytest.approx((456,270,984,930))
    assert h.transformed_brackets([0,0,100,100],1,(0,0)) == (8,8,105,105)


def test_edge_brackets_stay_inside_canvas():
    bb=h.transformed_brackets([1250,400,670,680],1,(0,0),1.08)
    assert 8 <= bb[0] < bb[2] <= 1912 and 8 <= bb[1] < bb[3] <= 1072


def test_name_photo_and_face_rectangles_are_disjoint():
    bb=h.transformed_brackets(BOX,1,(0,0))
    name,photo=h.side_layout(bb,550,194,(400,524))
    assert name[2] < bb[0] < bb[2] < photo[0]
    for r in (name,photo):
        assert 40 <= r[0] < r[2] <= 1880 and 40 <= r[1] < r[3] <= 1040


def test_no_space_is_an_actionable_hold():
    with pytest.raises(ValueError,match="name does not fit"):
        h.side_layout([200,200,900,900],550,194)
    with pytest.raises(ValueError,match="mugshot does not fit"):
        h.side_layout([750,200,1600,900],550,194,(400,524))


@pytest.mark.parametrize("age", [None,True,"27",27.5,0,-2,131,float("nan")])
def test_unverified_or_invalid_age_is_not_invented(age):
    assert h.age_label({"name_verified":True,"age":age}) == ""


def test_valid_age_defaults_visible_and_explicit_hide_is_respected():
    assert h.age_label({"name_verified":True,"age":27}) == "AGE 27"
    assert h.age_label({"name_verified":True,"age":27.0}) == "AGE 27"
    assert h.age_label({"name_verified":False,"age":27}) == ""
    assert h.age_label({"name_verified":True,"age":27,"show_age":False}) == ""


def test_caption_is_neutral_by_default_and_explicit_copy_is_retained():
    assert h.mugshot_caption({}) == "booking photo"
    assert h.mugshot_caption({"mugshot_caption":"her mugshot"}) == "her mugshot"


def test_live_candidate_selection_rejects_distant_false_detection():
    tree=ast.parse(Path(h.__file__).with_name("house_intro.py").read_text(encoding="utf-8"))
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="_defendant_face")
    g={"PLAN":{"span":[0,20],"face_priors":{"defendant":[1100,700,600]}},
       "_P":lambda x: Path("___missing_audit___")/x,
       "checked_box":h.checked_box,"box_center":h.box_center,"prior_box":h.prior_box,"near_reference":h.near_reference}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),"candidate", "exec"),g)
    assert g["_defendant_face"]([[900,200,250,250]],5) is None
    good=[800,400,600,600]
    assert g["_defendant_face"]([[900,200,250,250],good],5) == good


def test_large_valid_age_is_visible():
    assert h.age_label({"name_verified":True,"age":100}) == "AGE 100"


def test_layout_swaps_sides_when_name_does_not_fit_left():
    side,ns,ps=h.fit_sides([450,250,1120,900],600,(400,500))
    assert side == "right" and ns == 1 and .65 <= ps < 1
    name,photo=h.side_layout([450,250,1120,900],600,194,(300,375),name_side=side)
    assert photo[2] < 450 < 1120 < name[0]


def test_photo_scales_slightly_for_close_face_without_hold():
    side,ns,ps=h.fit_sides([760,315,1420,1072],550,(436,552))
    assert side == "left" and ns == 1 and .9 < ps < 1


def test_impossible_gutters_hold():
    with pytest.raises(ValueError,match="no readable space"):
        h.fit_sides([300,200,1650,1000],550,(436,552))


def test_reviewed_override_rejects_changed_pixels_at_same_timestamp():
    override={"box":BOX,"source_s":STAMP,"source":"visual review","frame_sha256":FRAME_SHA}
    with pytest.raises(ValueError,match="pixels changed"):
        h.reviewed_box(override,STAMP,frame_sha256="b"*64)
    del override["frame_sha256"]
    with pytest.raises(ValueError,match="requires frame_sha256"):
        h.reviewed_box(override,STAMP,frame_sha256=FRAME_SHA)


def test_label_and_photo_stack_on_the_roomy_side_when_neither_split_fits():
    # face hard against the left edge: no room on the left for either piece
    bb = (60, 300, 520, 800)
    side, ns, ps = h.fit_sides(bb, 560, (420, 520))
    assert side == "right-stack" and ns == 1.0 and ps >= .65
    name, photo = h.side_layout(bb, 560, 160, (420, 520), name_side=side)
    assert name[0] >= bb[2] and photo[0] >= bb[2]
    assert photo[1] >= name[3] and photo[3] <= 1080 - 40


def test_a_split_still_wins_when_it_fits():
    side, _, _ = h.fit_sides((700, 300, 1200, 800), 560, (420, 520))
    assert side in ("left", "right")
