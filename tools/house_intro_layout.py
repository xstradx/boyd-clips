"""Pure, local geometry and labels for the house intro freeze frame."""
import math

CANVAS = (1920, 1080)


def checked_box(box, canvas=CANVAS):
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        raise ValueError("freeze face box must be [x, y, width, height]")
    if any(isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v) for v in box):
        raise ValueError("freeze face box must contain finite numbers")
    x, y, w, h = map(float, box)
    if w < 20 or h < 20 or x < 0 or y < 0 or x + w > canvas[0] or y + h > canvas[1]:
        raise ValueError("freeze face box must fit inside the 1920x1080 defendant tile")
    return x, y, w, h


def box_center(box):
    x, y, w, h = box
    return x + w / 2, y + h / 2


def prior_box(prior):
    cx, cy, w = map(float, prior[:3])
    return cx - w / 2, cy - w * .6, w, w * 1.2


def near_reference(box, ref, distance=.5):
    """Reject detector/track jumps larger than half the reference face width."""
    try:
        x, y, w, h = checked_box(list(box[:4]))
        rx, ry = box_center(ref)
        return (.45 <= w / ref[2] <= 2.2 and .45 <= h / ref[3] <= 2.2
                and math.hypot(x + w / 2 - rx, y + h / 2 - ry) <= distance * ref[2])
    except (ValueError, TypeError, ZeroDivisionError):
        return False


def reviewed_box(override, source_s, fps=30, frame_sha256=None):
    """An override names the exact source frame reviewed, never a nearby stale shot."""
    if override is None:
        return None
    if not isinstance(override, dict) or not isinstance(override.get("source"), str) or not override["source"].strip():
        raise ValueError("intro.freeze_face requires a visual-review source note")
    stamp = override.get("source_s")
    if isinstance(stamp, bool) or not isinstance(stamp, (int, float)) or not math.isfinite(stamp):
        raise ValueError("intro.freeze_face.source_s must identify its reviewed source frame")
    if abs(float(stamp) - source_s) > 1 / (fps * 100):
        raise ValueError(f"intro.freeze_face is stale: reviewed {stamp}, actual freeze source {source_s:.9f}; review that frame")
    expected = override.get("frame_sha256")
    if not isinstance(expected, str) or len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
        raise ValueError("intro.freeze_face requires frame_sha256 of the reviewed decoded BGR24 frame")
    if expected != frame_sha256:
        raise ValueError("intro.freeze_face pixels changed; review the actual decoded freeze frame")
    return checked_box(override.get("box"))


def freeze_frame_time(scene_start, fps=30):
    return math.ceil(scene_start * fps - 1e-9) / fps


def zoom_limit(box, canvas=CANVAS):
    return max(1.0, min(1.55, canvas[0] * .32 / box[2], canvas[1] * .65 / box[3]))


def transformed_brackets(box, zoom, origin, expansion=1.0, canvas=CANVAS):
    x, y, w, h = box
    cx = (x + w / 2 - origin[0]) * zoom
    cy = (y + h / 2 - origin[1]) * zoom
    hw, hh = w * zoom * .55 * expansion, h * zoom * .55 * expansion
    return (max(8, cx - hw), max(8, cy - hh),
            min(canvas[0] - 8, cx + hw), min(canvas[1] - 8, cy + hh))


def age_label(intro):
    age = intro.get("age")
    valid = isinstance(age, (int, float)) and not isinstance(age, bool) and math.isfinite(age) and age == int(age) and 0 < age <= 130
    return f"AGE {int(age)}" if intro.get("name_verified") and intro.get("show_age", True) and valid else ""


def mugshot_caption(intro):
    return str(intro.get("mugshot_caption") or "booking photo")


def fit_sides(bracket_box, name_width, photo_size=None, canvas=CANVAS):
    """Keep the preferred left label when readable; otherwise swap the two sides."""
    spaces = {"left": bracket_box[0] - 80, "right": canvas[0] - bracket_box[2] - 80}
    for side in ("left", "right"):
        other = "right" if side == "left" else "left"
        ns = min(1., spaces[side] / name_width)
        ps = min(1., (spaces[other] - 2) / photo_size[0], (canvas[1] - 82) / photo_size[1]) if photo_size else 1.
        if ns >= .75 and ps >= .65:
            return side, ns, ps
    if photo_size:
        # Neither split fits (defendant at the edge of a two-shot, dead bodies -2mn6E0yv4I 2026-10-12): stack the
        # label above the photo on the side that has room.
        for side in sorted(spaces, key=spaces.get, reverse=True):
            ns = min(1., spaces[side] / name_width)
            ps = min(1., (spaces[side] - 2) / photo_size[0], (canvas[1] - 82 - 230) / photo_size[1])
            if ns >= .75 and ps >= .65:
                return side + "-stack", ns, ps
    raise ValueError("no readable space beside the freeze face for its label and mugshot; choose a wider source framing")


def side_layout(bracket_box, name_width, name_height, photo_size=None, canvas=CANVAS, name_side="left"):
    """Place full text rectangles left and the rotated photo right, with safe gaps."""
    x0, y0, x1, y1 = bracket_box
    margin, gap = 40.0, 40.0
    left = name_side.startswith("left")
    stack = name_side.endswith("-stack")
    name_space = x0 - gap - margin if left else canvas[0] - margin - x1 - gap
    if name_width > name_space:
        raise ValueError("freeze name does not fit beside the face; choose a wider source framing")
    nx = x0 - gap - name_width if left else x1 + gap
    ny = min(max(margin, (y0 + y1 - name_height) / 2), canvas[1] - margin - name_height)
    if stack and photo_size:
        ny = max(margin, (canvas[1] - name_height - gap - photo_size[1]) / 2)
    name = (nx, ny, nx + name_width, ny + name_height)
    photo = None
    if photo_size:
        pw, ph = photo_size
        if stack:
            px = x0 - gap - pw if left else x1 + gap
            py = ny + name_height + gap
            if px < margin or px + pw > canvas[0] - margin or py + ph > canvas[1] - margin:
                raise ValueError("freeze label and mugshot do not fit stacked beside the face; choose a wider framing")
            return name, (px, py, px + pw, py + ph)
        px = x1 + gap if left else x0 - gap - pw
        if px < margin or px + pw > canvas[0] - margin or ph > canvas[1] - 2 * margin:
            raise ValueError("freeze mugshot does not fit right of the face; choose a wider source framing")
        py = min(max(margin, (y0 + y1 - ph) / 2), canvas[1] - margin - ph)
        photo = (px, py, px + pw, py + ph)
    return name, photo
