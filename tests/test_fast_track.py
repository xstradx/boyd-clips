"""house_prep fast face tracking (2026-10-10): sparse sampling + interpolation, ROI search, and the CPU fallback."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))
import house_prep as hp  # noqa: E402


def test_sample_frames_cover_the_span_at_the_step():
    assert hp.sample_frames(20, 6) == [0, 6, 12, 18]
    assert hp.sample_frames(5, 2) == [0, 2, 4]
    assert hp.sample_frames(7, 0) == list(range(7))            # a bad step never loops forever


def test_interp_track_is_exact_at_samples_for_a_still_face_and_smooth_for_a_moving_one():
    tnf = 120
    a = np.full((tnf, 4), np.nan, np.float32)
    for n in range(0, tnf, 6):
        a[n] = (100 + n, 200, 50, 60)                           # drifts 1 px/frame
    out = hp.interp_track(a, tnf)
    assert out.shape == (tnf, 4)
    assert np.allclose(out[:, 2:], [50, 60])
    mid = out[20:100, 0]
    assert np.abs(mid - (100 + np.arange(20, 100))).max() < 1.0   # linear motion survives interpolation + median
    assert np.abs(np.diff(out[:, 0])).max() <= 1.01                # no jumps


def test_interp_track_matches_dense_sampling_on_smooth_motion():
    tnf = 300
    t = np.arange(tnf)
    truth = np.stack([500 + 80 * np.sin(t / 40), 300 + 20 * np.cos(t / 55), np.full(tnf, 200.0), np.full(tnf, 240.0)], 1).astype(np.float32)
    dense = np.full((tnf, 4), np.nan, np.float32)
    dense[::2] = truth[::2]
    sparse = np.full((tnf, 4), np.nan, np.float32)
    sparse[::6] = truth[::6]
    d = np.abs(hp.interp_track(dense, tnf) - hp.interp_track(sparse, tnf))
    assert d.max() < 1.0                                        # 5/s vs 15/s differ by under a pixel on smooth motion


def test_roi_window_is_inside_the_frame_quantised_and_holds_the_face():
    for box in [(900, 400, 390, 480), (0, 0, 40, 50), (1880, 1040, 40, 40), (800, 300, 212, 260)]:
        x0, y0, x1, y1 = hp.roi_window(box)
        assert 0 <= x0 < x1 <= hp.W and 0 <= y0 < y1 <= hp.H
        assert (x1 - x0) % hp.ROI_QUANT == 0 or x1 - x0 == hp.W
        assert (y1 - y0) % hp.ROI_QUANT == 0 or y1 - y0 == hp.H
        bx, by, bw, bh = box
        assert x0 <= bx and bx + bw <= x1 and y0 <= by and by + bh <= y1


def test_faces_in_crop_roi_returns_the_same_face_as_the_whole_frame_and_searches_less():
    import cv2  # noqa: F401
    fr = np.zeros((720, 1280, 3), np.uint8)
    crop = (80, 190, 540, 300)
    # a face that sits at (400, 300, 200, 250) in the 1920x1080 frame
    face_full = (400.0, 300.0, 200.0, 250.0)

    class Det:
        def __init__(self):
            self.size = None
            self.areas = []

        def setInputSize(self, s):
            self.size = s

        def detect(self, img):
            self.areas.append(img.shape[0] * img.shape[1])
            return 1, None

    det = Det()
    faces, whole = hp.faces_in_crop(det, fr, crop, face_full, 1.0, False)
    # nothing is found in the window -> falls back to the whole frame (and says so)
    assert faces == [] and whole is True
    assert det.areas[0] < hp.W * hp.H and det.areas[-1] == hp.W * hp.H


def test_faces_in_crop_roi_offsets_boxes_back_to_the_crop_frame(monkeypatch):
    fr = np.zeros((720, 1280, 3), np.uint8)
    crop = (0, 0, 640, 360)                                       # 3x upscale to 1920x1080 in both axes

    class Det:
        def setInputSize(self, s):
            self.s = s

        def detect(self, img):
            return 1, np.array([[10, 20, 30, 40, 0.9]], np.float32)

    last = (900.0, 500.0, 120.0, 150.0)
    x0, y0, _, _ = hp.roi_window(last)
    faces, whole = hp.faces_in_crop(Det(), fr, crop, last, 1.0, False)
    assert whole is False
    assert abs(faces[0][0] - (10 + x0)) <= 3 and abs(faces[0][1] - (20 + y0)) <= 3
    assert faces[0][2] == 30 and faces[0][3] == 40
    # at 0.5 scale the detector sees half-size pixels; boxes come back in the full 1920x1080 frame
    faces2, _ = hp.faces_in_crop(Det(), fr, crop, last, 0.5, False)
    assert faces2[0][2] == 60 and faces2[0][3] == 80


def test_run_track_lost_counter_and_stats_follow_the_step(monkeypatch, tmp_path):
    """A face seen only in the first 2 s is lost for good after 1.5 s; the stats count samples, not every 2nd frame."""
    span = [100.0, 110.0]
    tnf = 300
    step = 6

    def fake_pool_job(job):
        out = {}
        for n in range(job[2], job[3]):
            if n % job[6] == 0:
                out[n] = {"boyd": [[900.0, 400.0, 200.0, 240.0]] if n < 60 else [], "defendant": [[1000.0, 400.0, 200.0, 240.0]]}
        return out

    class Ex:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def map(self, f, jobs): return [fake_pool_job(j) for j in jobs]

    monkeypatch.setattr(hp, "ProcessPoolExecutor", Ex)
    crops = {"boyd": (0, 0, 640, 360), "defendant": (640, 0, 640, 360)}
    priors = {"boyd": (1000.0, 520.0, 200.0), "defendant": (1100.0, 520.0, 200.0)}
    out, stats = hp.run_track(Path("x.mp4"), 0.0, span, crops, priors, {}, {"fullcam": [], "boyd_off": [], "defendant_off": []}, 2, step, 1.0, True)
    assert out["boyd"].shape == (tnf, 4) and out["defendant"].shape == (tnf, 4)
    assert stats["boyd"]["of"] == len(range(0, tnf, step)) == 50
    assert stats["boyd"]["detected"] == 10 and stats["defendant"]["detected"] == 50
    assert stats["boyd"]["lost_over_3s"]                          # searched and not found for 3 s or more
    assert np.isfinite(out["boyd"]).all()


def test_detector_is_cpu_opencv_yunet_cached_per_scale():
    """No GPU backend is required: the detector is OpenCV YuNet on the CPU (measured 2026-10-10: this cv2 build has
    no CUDA, and the YuNet onnx has a fixed 640x640 input, so onnxruntime-gpu cannot take a 1920x1080 crop)."""
    import cv2
    hp._DET.clear()
    det = hp._detector(0.5)
    assert isinstance(det, cv2.FaceDetectorYN)
    assert hp._detector(0.5) is det and hp._detector(1.0) is not det


def test_whole_frame_path_is_the_old_search():
    """roi=False at scale 1.0 resizes the crop to 1920x1080 and detects once: the pre-2026-10-10 behaviour."""
    fr = np.zeros((720, 1280, 3), np.uint8)
    seen = []

    class Det:
        def setInputSize(self, s):
            seen.append(("size", s))

        def detect(self, img):
            seen.append(("img", img.shape[1::-1]))
            return 1, np.array([[5, 6, 7, 8, 0.9]], np.float32)

    faces, whole = hp.faces_in_crop(Det(), fr, (0, 0, 640, 360), None, 1.0, True)
    assert whole and faces == [[5.0, 6.0, 7.0, 8.0]]
    assert ("img", (1920, 1080)) in seen
