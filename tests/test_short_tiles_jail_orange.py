"""short_tiles.jail_orange_person: the one lectern face in county-jail orange is the defendant.

VKbTbQ8mex8:10946 (2026-10-01): counsel out-talked the defendant and the Short framed counsel. Fixture: the source
frame at file second 600 (stream ~11905); face boxes measured with YuNet on it.
"""
from pathlib import Path

import cv2
import numpy as np

from boydclips.short_tiles import Tile, jail_orange_person, jail_orange_share

FRAME = Path(__file__).parent / "fixtures" / "short_tiles" / "huffman_orange_center.jpg"
COURTROOM = Tile(x=640, y=0, w=640, h=360)
COUNSEL = (743.0, 101.0, 54.0, 74.0)
DEFENDANT = (952.0, 117.0, 45.0, 80.0)
OFFICER = (1165.0, 159.0, 51.0, 58.0)


def test_the_defendant_in_orange_is_picked_over_counsel():
    frame = cv2.imread(str(FRAME))
    got = jail_orange_person([frame], [COUNSEL, DEFENDANT, OFFICER], COURTROOM)
    assert got is not None and got[0] == 1
    assert got[1][1] > 0.5 and max(got[1][0], got[1][2]) < 0.05


def test_counsel_shoulder_to_shoulder_with_him_is_not_picked():
    # the Short's own probe frame (stream 12266): counsel's chest box catches some of the defendant's orange
    frame = cv2.imread(str(Path(__file__).parent / "fixtures" / "short_tiles" / "huffman_counsel_shoulder.jpg"))
    people = [(761.0, 130.0, 42.0, 57.0), (872.0, 124.0, 47.0, 76.0), (1022.0, 163.0, 36.0, 49.0),
              (1128.0, 103.0, 53.0, 80.0)]          # counsel, defendant, officer, second lawyer
    got = jail_orange_person([frame], people, Tile(x=644, y=12, w=620, h=338))
    assert got is not None and got[0] == 1


def test_no_orange_falls_through():
    frame = cv2.imread(str(FRAME))
    assert jail_orange_person([frame], [COUNSEL, OFFICER], COURTROOM) is None


def test_two_people_in_orange_is_no_answer():
    img = np.zeros((360, 640, 3), np.uint8)
    img[:, :] = (120, 60, 20)                                   # dark blue suits everywhere
    img[150:360, 40:220] = (0, 110, 240)                         # orange torso under face 1
    img[150:360, 360:560] = (0, 110, 240)                        # orange torso under face 2
    tile = Tile(x=0, y=0, w=640, h=360)
    assert jail_orange_share(img, (100, 40, 60, 80), tile) > 0.5
    assert jail_orange_person([img], [(100, 40, 60, 80), (420, 40, 60, 80)], tile) is None
