"""Offline R4 regressions against the actual house geometry/composition functions.

Synthetic pixels establish transforms, not source identity or audiovisual review.
The script's render-time module body is deliberately not imported or executed.
"""
import ast
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import pytest

from boydclips.source_frame import available_tile_fit, fit_available_tile, tile_box_to_source


ROOT = Path(__file__).resolve().parents[1]
AVAILABLE = [6, 186, 628, 348]
TIGHT = [140, 186, 464, 348]
FACE = (300., 250., 350., 300.)
GROUND = (21, 24, 29)


def source_frame():
    source = np.zeros((720, 1280, 3), np.uint8)
    source[190:230, 8:48] = (255, 0, 0)
    source[190:230, 590:630] = (0, 255, 0)
    source[250:300, 300:350] = (0, 0, 255)
    return source


def tracked_face(source_box, crop=TIGHT):
    x, y, bw, bh = crop
    x0, y0, x1, y1 = source_box
    return ((x0 - x) * 1920 / bw, (y0 - y) * 1080 / bh,
            (x1 - x0) * 1920 / bw, (y1 - y0) * 1080 / bh)


def house_scope(xs=(960,), *, left='defendant', available=True, fullcam=False):
    """Execute real function definitions only; never argparse/config/media jobs."""
    names = {'tface', 'available_camera', 'panel_x0', 'layout', 'xform', 'in_fullcam',
             'screen_face', 'head_box', 'torso_box', 'heads_on', 'inter', 'area',
             'bracket_box', 'compose'}
    tree = ast.parse((ROOT / 'tools/house_longform.py').read_text(encoding='utf-8'))
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    count = len(xs)
    scope = {'np': np, 'cv2': cv2, 'Image': Image, 'ImageDraw': ImageDraw, 'ImageFilter': ImageFilter,
             'available_tile_fit': available_tile_fit, 'fit_available_tile': fit_available_tile,
             'tile_box_to_source': tile_box_to_source, 'W': 1920, 'H': 1080, 'FPS': 30,
             'TNF': count, 'NF': count, 'S0': 100., 'SRC_T': [100. + i / 30 for i in range(count)],
             'TILE': {'defendant': TIGHT, 'boyd': [800, 186, 464, 348]},
             'PLAN': {'source_tiles': {'defendant': AVAILABLE, 'boyd': [646, 186, 628, 348]}}
                     if available else {},
             'LEFT_WHO': left, 'RIGHT_WHO': 'boyd' if left == 'defendant' else 'defendant',
             'XS': xs, 'zoom_at': lambda n: 1.12, 'shot_start': [0] * count,
             'shot': ['both'] * count, 'SPAN_FX': {}, 'GROUND': GROUND,
             'FULLCAM': (99., 102.) if fullcam else (0., 0.), 'SAFE': 64,
             'SUB_BAND': (153.6, 925, 1766.4, 1035)}
    scope['tile_calls'] = []

    def legacy_tile(frame, who, z=1., s=None):
        scope['tile_calls'].append((who, z))
        return Image.new('RGBA', (1920, 1080), (60, 60, 60, 255))

    scope['tile'] = legacy_tile
    scope['track'] = {'defendant': [tracked_face(FACE)] * count,
                      'boyd': [(800., 200., 180., 160.)] * count}
    exec(compile(ast.Module(body=functions, type_ignores=[]), 'house_geometry_actual', 'exec'), scope)
    return scope


def blue_pixel_box(image):
    ys, xs = np.where(np.asarray(image)[:, :, 2] > 200)
    assert xs.size, 'synthetic face must be present in the composed pixels'
    return (float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1))


@pytest.mark.parametrize('width,height', [(960, 1080), (1920, 1080), (321, 799), (1, 1080)])
def test_shared_fit_uses_integer_size_and_padding_for_face_projection(width, height):
    fit = available_tile_fit(AVAILABLE, width, height, (1280, 720))
    assert fit.fitted_width <= width and fit.fitted_height <= height
    assert fit.dx == (width - fit.fitted_width) // 2
    assert fit.dy == (height - fit.fitted_height) // 2
    # Undo the actual tracked-tile coordinate system, not a second ad hoc scale.
    tracked = tracked_face(FACE)
    tile_box = (tracked[0], tracked[1], tracked[0] + tracked[2], tracked[1] + tracked[3])
    source_box = tile_box_to_source(tile_box, TIGHT, 1920, 1080)
    assert source_box == pytest.approx(FACE)
    box = fit.project_box(source_box)
    assert box == pytest.approx(((300 - 6) * fit.fitted_width / 628 + fit.dx,
                                 (250 - 186) * fit.fitted_height / 348 + fit.dy,
                                 (350 - 6) * fit.fitted_width / 628 + fit.dx,
                                 (300 - 186) * fit.fitted_height / 348 + fit.dy))
    if width > 1:
        pixels = fit_available_tile(source_frame(), AVAILABLE, width, height, GROUND)
        assert blue_pixel_box(pixels) == pytest.approx(box, abs=2.)


@pytest.mark.parametrize('box', [(-1, 0, 10, 10), (0, 0, 0, 10), (0, 0, float('nan'), 10),
                                (1270, 0, 20, 10), (0, 715, 10, 10)])
def test_bad_available_camera_fails_instead_of_reverting_to_tight_crop(box):
    with pytest.raises(ValueError):
        fit_available_tile(source_frame(), box, 960, 1080)


def test_projected_face_is_clipped_to_visible_source_and_absent_outside_it():
    fit = available_tile_fit(AVAILABLE, 960, 1080)
    clipped = fit.project_box((0, 190, 20, 220), clip=True)
    assert clipped[0] == fit.dx
    assert fit.project_box((0, 10, 20, 30), clip=True) is None


def test_single_defendant_panel_preserves_edges_and_does_not_use_old_tile_or_push():
    scope = house_scope((1920,))
    final = scope['compose'](Image.fromarray(source_frame()), scope['track'], 0)
    expected = fit_available_tile(source_frame(), AVAILABLE, 1920, 1080, GROUND)
    assert np.array_equal(np.asarray(final)[:, :, :3], expected)
    assert not scope['tile_calls']
    assert int((np.asarray(final)[:, :, 0] > 200).sum()) > 1500
    assert int((np.asarray(final)[:, :, 1] > 200).sum()) > 1500


@pytest.mark.parametrize('left', ['defendant', 'boyd'])
def test_split_face_matches_composed_pixels_and_overlays_avoid_the_actual_face(left):
    scope = house_scope(left=left)
    final = scope['compose'](Image.fromarray(source_frame()), scope['track'], 0)
    face, panel = scope['screen_face'](scope['track'], 'defendant', 0)
    assert face == pytest.approx(blue_pixel_box(final), abs=2.)
    assert panel == ((0, 960) if left == 'defendant' else (960, 1920))
    assert scope['tile_calls'] == [('boyd', 1.)]
    head = next(head for who, head, _ in scope['heads_on'](scope['track'], 0) if who == 'defendant')
    bracket = scope['bracket_box'](scope['track'], 'defendant', 0)
    assert head[0] < face[0] < face[2] < head[2]
    assert head[1] < face[1] < face[3] < head[3]
    assert bracket[0] < face[0] < face[2] < bracket[2]
    assert bracket[1] < face[1] < face[3] < bracket[3]
    assert scope['inter'](head, face)
    # The old reported face location is now clear of the true face, so an
    # avoidance check based on that box would have approved a collision.
    if left == 'defendant':
        assert face == pytest.approx((449.4267515923567, 371.8390804597701,
                                      525.859872611465, 448.2758620689655))
        assert not scope['inter']((376.55, 198.62, 583.45, 353.79), face)


@pytest.mark.parametrize('left', ['defendant', 'boyd'])
def test_slide_and_single_endpoints_use_the_same_pixel_and_face_transform(left):
    widths = (0., .51, 150.25, 700.6, 960., 1350.2, 1919.49, 1920.)
    scope = house_scope(widths, left=left)
    source = source_frame()
    for n in range(len(widths)):
        final = scope['compose'](Image.fromarray(source), scope['track'], n)
        parts = scope['layout'](scope['track'], n)
        part = next((p for p in parts if p[0] == 'defendant'), None)
        reported = scope['screen_face'](scope['track'], 'defendant', n)
        if part is None:
            assert reported is None
            continue
        _, d0, d1, _, _ = part
        width, px = round(d1 - d0), round(d0)
        fit = available_tile_fit(AVAILABLE, width, 1080)
        projected = fit.project_box(FACE)
        expected = (projected[0] + px, projected[1], projected[2] + px, projected[3])
        assert reported[0] == pytest.approx(expected)
        assert reported[1] == (px, px + width)
        if width >= 150:
            assert reported[0] == pytest.approx(blue_pixel_box(final), abs=2.)


def test_edge_face_projection_matches_available_camera_not_the_tight_tracking_crop():
    scope = house_scope()
    # Partly outside the old crop, entirely inside the available source tile.
    edge_face = (10., 250., 50., 300.)
    scope['track']['defendant'] = [tracked_face(edge_face)]
    source = np.zeros((720, 1280, 3), np.uint8)
    source[250:300, 10:50] = (0, 0, 255)
    final = scope['compose'](Image.fromarray(source), scope['track'], 0)
    box, _ = scope['screen_face'](scope['track'], 'defendant', 0)
    assert box == pytest.approx(blue_pixel_box(final), abs=2.)


def test_boyd_and_no_available_metadata_keep_legacy_framing():
    scope = house_scope((0., 1920.), available=False)
    scope['compose'](Image.fromarray(source_frame()), scope['track'], 0)
    scope['compose'](Image.fromarray(source_frame()), scope['track'], 1)
    assert scope['tile_calls'] == [('boyd', 1.12), ('defendant', 1.12)]
    scope = house_scope((0.,))
    scope['compose'](Image.fromarray(source_frame()), scope['track'], 0)
    assert scope['tile_calls'] == [('boyd', 1.12)]


def test_fullcam_remains_an_explicit_unchanged_exception_without_overlay_projection():
    scope = house_scope(fullcam=True)
    source = source_frame()
    final = scope['compose'](Image.fromarray(source), scope['track'], 0)
    old_crop = cv2.fastNlMeansDenoisingColored(np.ascontiguousarray(source[0:612, 96:1184]),
                                             None, 3, 3, 5, 13)
    old = Image.fromarray(old_crop).resize((1920, 1080), Image.LANCZOS).filter(
        ImageFilter.UnsharpMask(1.6, 80, 3)).convert('RGBA')
    assert np.array_equal(np.asarray(final), np.asarray(old))
    assert scope['screen_face'](scope['track'], 'defendant', 0) is None
    assert scope['heads_on'](scope['track'], 0) == []
    assert scope['bracket_box'](scope['track'], 'defendant', 0) is None
    assert not scope['tile_calls']
