"""The faster grade preserves the selected look, clipping, and channel mixing."""
import cv2
import numpy as np
import pytest

from boydclips.house_grade import affine, apply


@pytest.mark.parametrize("contrast,saturation,brightness", [(1, 1, 0), (1.08, 1.5, 0), (1.3, 0, -.05)])
def test_uint8_grade_matches_float_reference(contrast, saturation, brightness):
    rgb = np.random.default_rng(42).integers(0, 256, (120, 160, 3), dtype=np.uint8)
    mat = affine(contrast, saturation, brightness)
    expected = np.clip(cv2.transform(rgb.astype(np.float32), mat), 0, 255).astype(np.uint8)
    actual = apply(rgb, mat)
    assert actual.dtype == np.uint8
    assert actual.shape == rgb.shape
    assert np.abs(actual.astype(np.int16) - expected.astype(np.int16)).max() <= 1


def test_grade_clips_instead_of_wrapping_and_preserves_neutral_whites():
    rgb = np.array([[[0, 0, 0], [255, 255, 255], [255, 0, 0], [0, 255, 0], [140, 110, 80]]], dtype=np.uint8)
    actual = apply(rgb, affine(1.08, 1.5))
    assert actual[0, 0].max() == 0
    assert actual[0, 1].min() == 255
    assert actual[0, 2, 0] == 255 and actual[0, 2, 1] == 0
    # A neutral or disabled implementation must fail this control.
    assert not np.array_equal(actual, rgb)


def test_grade_does_not_modify_matrix_or_input():
    rgb = np.full((4, 5, 3), 127, dtype=np.uint8)
    mat = affine(1.08, 1.5)
    before = mat.copy()
    apply(rgb, mat)
    np.testing.assert_array_equal(mat, before)
    assert np.all(rgb == 127)
