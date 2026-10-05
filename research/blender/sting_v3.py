"""TTT sting v3 - the v2 concept (gavel strike launches the star), made smooth.

Run:  blender -b --python sting_v3.py

Nathan, 2026-09-28: "remake the ttt intro smoother and better".

What v3 changes against v2 (sting_v2.py is left untouched as the rollback):

  * MOTION BLUR ON. v2 had none, so at 30 fps the star's 720-degree spin and the
    strikes stepped visibly frame to frame. A half-frame shutter is what makes
    30 fps motion read as continuous.
  * LONGER, SOFTER ENTRANCES. Letters travel 9 frames (v2: 6) with a 3-frame
    stagger, and arrive over-sheared, settling onto the mark's own 9.08 deg lean
    (STING-SPEC 0.2 - the shear is the mark's grammar).
  * THE STAR FLIES A REAL PATH. v2 keyed x, z and rotation on separate bezier
    channels, so the arc's velocity was whatever the handles happened to give.
    v3 samples one eased parameter every frame and derives position, arc and
    spin from it - the star decelerates into its slot and lands exactly upright.
  * THE GAVEL HAS WEIGHT. The first T winds back (tilts about its foot) before
    each strike and squashes on contact; the frame shake decays smoothly.
  * A SLOW PUSH-IN across the whole piece, a small lockup pulse when the star
    lands, then a red rule draws out and TEXAS TRIAL TRACKER rises in.
  * EASED EXIT. The fade to black is an ease-in-out, not a linear ramp.
  * GRAIN (STING-SPEC 3.4, 0.0015 linear) so the flat ground survives VP9.

30 fps to match the long-form body (render.py forces fps=<body fps> on the
intro branch, so a 60 fps master would just be decimated).
"""
import math
import os

import bpy

FPS = 30
F_START, F_END = 1, 90                  # 3.000 s

F_T_IN = ((1, 10), (4, 13), (7, 16))    # letters: start, land
F_LIFT1_START, F_LIFT1_TOP, F_HIT1 = 19, 24, 27
F_LIFT2_START, F_LIFT2_TOP, F_HIT2 = 29, 34, 37   # 10 f = 333 ms (recording: 322)
F_STAR_LAND = 57
F_RULE = (58, 68)
F_TEXT = (61, 72)
F_HOLD_TO, F_FADE_TO = 78, 90

IN_FROM_PX = 120.0
LIFT1_PX, LIFT2_PX = 80.0, 140.0
TILT1_DEG, TILT2_DEG = -7.0, -11.0
MARK_DZ = 42.0                          # mark sits above centre to make room for the tagline
RULE_W = 600.0                          # red rule under the mark, px

EASE_ARRIVE = (0.33, 1.0, 0.68, 1.0)    # easeOutCubic
EASE_STRIKE = (0.70, 0.0, 1.0, 1.0)
EASE_LIFT = (0.25, 0.0, 0.35, 1.0)
EASE_INOUT = (0.42, 0.0, 0.58, 1.0)
EASE_OUT_QUART = (0.25, 1.0, 0.5, 1.0)

LEAN_DEG = 9.08
K_REST = math.tan(math.radians(LEAN_DEG))
K_START = 3.0 * K_REST

RES_X, RES_Y = 1920, 1080
MARK_W_PX = 680.0
STEM_W, BAR_W = 123.0, 373.7
Z_BAR_BOT, Z_BAR_TOP = 284.0, 382.0
STEM_CX = (249.2, 646.2, 1043.2)
STAR_CX, STAR_CZ, STAR_R = 1247.0, 364.5, 173.0
STAR_REST_X, STAR_REST_Z = 175.0, 44.0
STAR_LIE_DEG = 68.0
STAR_SPINS = 2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FONT = os.path.join(HERE, "graphics", "fonts_static", "Oswald-Medium.ttf")
SEQ = os.path.join(HERE, "renders", "seq_v3")


def srgb_to_linear(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_lin(h):
    return tuple(srgb_to_linear(int(h[i:i + 2], 16)) for i in (0, 2, 4))


GROUND = hex_lin("15181D")
INK = hex_lin("F2EEE3")
RED = hex_lin("D42B2B")
MUTED = hex_lin("A8A49C")


def bezier_ease(t, x1, y1, x2, y2):
    """CSS cubic-bezier evaluated at time t (Newton + bisection on x)."""
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0

    def bx(s):
        return 3 * x1 * s * (1 - s) ** 2 + 3 * x2 * s * s * (1 - s) + s ** 3

    def by(s):
        return 3 * y1 * s * (1 - s) ** 2 + 3 * y2 * s * s * (1 - s) + s ** 3

    lo, hi, s = 0.0, 1.0, t
    for _ in range(60):
        x = bx(s)
        if abs(x - t) < 1e-7:
            break
        if x < t:
            lo = s
        else:
            hi = s
        s = (lo + hi) / 2
    return by(s)


# ---------------------------------------------------------------- fcurves
def get_fcurves(idd):
    ad = idd.animation_data
    return ad.action.layers[0].strips[0].channelbag(ad.action_slot).fcurves


def find_fc(idd, path, index=-1):
    for fc in get_fcurves(idd):
        if fc.data_path == path and (index < 0 or fc.array_index == index):
            return fc
    raise RuntimeError("fcurve not found: %s[%d]" % (path, index))


def css_ease(fc, seg, x1, y1, x2, y2):
    """Same as sting_v2.css_ease: author only the two inner handles."""
    k0, k1 = fc.keyframe_points[seg], fc.keyframe_points[seg + 1]
    k0.interpolation = 'BEZIER'
    f0, v0 = k0.co
    f1, v1 = k1.co
    df, dv = f1 - f0, v1 - v0
    k0.handle_right_type = 'FREE'
    k0.handle_right = (f0 + x1 * df, v0 + y1 * dv)
    k1.handle_left_type = 'FREE'
    k1.handle_left = (f0 + x2 * df, v0 + y2 * dv)
    if k0.handle_left_type == 'FREE':
        k0.handle_left = (f0 - max(1.0, df * 0.25), v0)
    if k1.handle_right_type == 'FREE':
        k1.handle_right = (f1 + max(1.0, df * 0.25), v1)
    fc.update()


def key_prop(owner, path, index, keys, eases, fc_owner=None):
    """Key owner.<path>[index] (index -1 = scalar) and ease each segment.

    Keys are de-duplicated by frame; eases are re-aligned to the surviving
    segments (the v2 bug: a collapsed segment shifted every ease one late).
    A segment whose ease is None is a constant hold.
    """
    eases = list(eases) + [None] * max(0, len(keys) - 1 - len(eases))
    dk, de = [keys[0]], []
    for i in range(1, len(keys)):
        f, v = keys[i]
        if f == dk[-1][0]:
            dk[-1] = (f, v)
            continue
        dk.append((f, v))
        de.append(eases[i - 1])
    for f, v in dk:
        if index < 0:
            setattr(owner, path, v)
            owner.keyframe_insert(path, frame=f)
        else:
            getattr(owner, path)[index] = v
            owner.keyframe_insert(path, index=index, frame=f)
    idd = fc_owner or owner
    fc = find_fc(idd, _full_path(owner, path), index if index >= 0 else -1)
    for seg, e in enumerate(de):
        if seg + 1 >= len(fc.keyframe_points):
            break
        if e:
            css_ease(fc, seg, *e)
        else:
            fc.keyframe_points[seg].interpolation = 'CONSTANT'
    return fc


def _full_path(owner, path):
    if isinstance(owner, bpy.types.ID):
        return path
    return owner.path_from_id(path)


def key_linear(ob, path, index, samples):
    for f, v in samples:
        getattr(ob, path)[index] = v
        ob.keyframe_insert(path, index=index, frame=f)
    for k in find_fc(ob, path, index).keyframe_points:
        k.interpolation = 'LINEAR'


# ---------------------------------------------------------------- geometry
def mark_extent(K):
    xs, zs = [], []
    for cx in STEM_CX:
        for (x0, z0) in ((cx - BAR_W / 2, Z_BAR_TOP), (cx + BAR_W / 2, Z_BAR_TOP),
                         (cx - STEM_W / 2, 0.0), (cx + STEM_W / 2, 0.0)):
            xs.append(x0 - K * z0)
            zs.append(z0)
    xs += [STAR_CX - STAR_R * math.sin(math.radians(72)),
           STAR_CX + STAR_R * math.sin(math.radians(72))]
    zs += [STAR_CZ - STAR_R * math.cos(math.radians(36)), STAR_CZ + STAR_R]
    return min(xs), max(xs), min(zs), max(zs)


_X0, _X1, _Z0, _Z1 = mark_extent(K_REST)
SCALE = MARK_W_PX / (_X1 - _X0)
OFF_X = (_X0 + _X1) / 2.0
OFF_Z = (_Z0 + _Z1) / 2.0
MARK_BOTTOM = (_Z0 - OFF_Z) * SCALE      # world z of the stems' feet (before MARK_DZ)


def r2w(x0, z0, K=K_REST):
    return ((x0 - K * z0) - OFF_X) * SCALE, (z0 - OFF_Z) * SCALE


def letter_verts(cx, K):
    """One T, relative to its own stem foot, so it pivots, tilts and squashes
    about the point that touches the ground. The shear pivots on the baseline,
    so the feet never move and only the tops travel (STING-SPEC 3.1)."""
    verts = []
    for (xl, xr, zb, zt) in ((cx - STEM_W / 2, cx + STEM_W / 2, 0.0, Z_BAR_BOT),
                             (cx - BAR_W / 2, cx + BAR_W / 2, Z_BAR_BOT, Z_BAR_TOP)):
        for (x0, z0) in ((xl, zb), (xr, zb), (xr, zt), (xl, zt)):
            verts.append((((x0 - cx) - K * z0) * SCALE, 0.0, z0 * SCALE))
    return verts


def build_star():
    r_in = STAR_R * math.cos(math.radians(72)) / math.cos(math.radians(36))
    verts, faces = [(0.0, 0.0, 0.0)], []
    for i in range(10):
        ang = math.radians(90 + i * 36)
        rad = STAR_R if i % 2 == 0 else r_in
        verts.append((rad * math.cos(ang) * SCALE, 0.0, rad * math.sin(ang) * SCALE))
    for i in range(10):
        faces.append((0, 1 + i, 1 + (i + 1) % 10))
    return verts, faces


def new_obj(name, verts, faces, sc, loc=(0.0, 0.0, 0.0)):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    sc.collection.objects.link(ob)
    return ob


def fade_mat(name, rgb, start_alpha=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    e = nt.nodes.new('ShaderNodeEmission')
    e.inputs['Color'].default_value = (*rgb, 1.0)
    mx = nt.nodes.new('ShaderNodeMixShader')
    o = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(e.outputs['Emission'], mx.inputs[2])
    nt.links.new(mx.outputs[0], o.inputs['Surface'])
    mx.inputs[0].default_value = start_alpha
    mat.surface_render_method = 'BLENDED'
    return mat, mx.inputs[0]


def key_fac(mat, fac, keys, eases):
    return key_prop(fac, "default_value", -1, keys, eases, fc_owner=mat.node_tree)


# ---------------------------------------------------------------- scene
def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = RES_X, RES_Y
    sc.render.resolution_percentage = 100
    sc.render.fps, sc.render.fps_base = FPS, 1
    sc.frame_start, sc.frame_end = F_START, F_END
    sc.render.engine = 'BLENDER_EEVEE'
    if hasattr(sc.eevee, "taa_render_samples"):
        sc.eevee.taa_render_samples = 64
    sc.render.filter_size = 1.50
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.5
    sc.render.motion_blur_position = 'CENTER'
    if hasattr(sc.eevee, "motion_blur_steps"):
        sc.eevee.motion_blur_steps = 8

    w = bpy.data.worlds.new("W")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0, 0, 0, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.0
    sc.world = w

    cd = bpy.data.cameras.new("Cam")
    cd.type = 'ORTHO'
    cd.ortho_scale = float(RES_X)
    cd.clip_start, cd.clip_end = 1.0, 20000.0
    cam = bpy.data.objects.new("Cam", cd)
    cam.location = (0.0, -1000.0, 0.0)
    cam.rotation_euler = (math.radians(90), 0, 0)
    sc.collection.objects.link(cam)
    sc.camera = cam

    g = new_obj("GROUND", [(-RES_X, 0, -RES_Y), (RES_X, 0, -RES_Y),
                           (RES_X, 0, RES_Y), (-RES_X, 0, RES_Y)],
                [(0, 1, 2, 3)], sc, loc=(0.0, 400.0, 0.0))
    gm, gfac = fade_mat("M_GROUND", GROUND, 1.0)
    g.data.materials.append(gm)

    # LOCKUP (position + landing pulse) > SHAKE (strike jolt) > mark
    lockup = bpy.data.objects.new("LOCKUP", None)
    lockup.location = (0.0, 0.0, MARK_DZ)
    sc.collection.objects.link(lockup)
    shake = bpy.data.objects.new("SHAKE", None)
    sc.collection.objects.link(shake)
    shake.parent = lockup

    letters, mats = [], []
    for i, cx in enumerate(STEM_CX):
        me = bpy.data.meshes.new("T%d" % (i + 1))
        me.from_pydata(letter_verts(cx, K_REST), [], [(0, 1, 2, 3), (4, 5, 6, 7)])
        me.update()
        ob = bpy.data.objects.new("T%d" % (i + 1), me)
        fx, fz = r2w(cx, 0.0)
        ob.location = (fx, 0.0, fz)
        sc.collection.objects.link(ob)
        # shape key: the same T over-sheared, pivoting on its feet
        ob.shape_key_add(name="Basis")
        sk = ob.shape_key_add(name="OverShear")
        for v, co in zip(sk.data, letter_verts(cx, K_START)):
            v.co = co
        mat, fac = fade_mat("M_INK_%d" % (i + 1), INK)
        ob.data.materials.append(mat)
        ob.parent = shake
        letters.append(ob)
        mats.append((mat, fac))

    sv, sf = build_star()
    home = r2w(STAR_CX, STAR_CZ, 0.0)
    star = new_obj("STAR", sv, sf, sc, loc=(home[0], -1.0, home[1]))
    smat, _ = fade_mat("M_RED", RED, 1.0)
    star.data.materials.append(smat)
    star.parent = shake

    # red rule under the mark: a unit-wide bar scaled out from its centre
    rule_w, rule_h = RULE_W, 5.0
    rule_z = MARK_BOTTOM - 44.0
    rule = new_obj("RULE", [(-0.5, 0, -rule_h / 2), (0.5, 0, -rule_h / 2),
                            (0.5, 0, rule_h / 2), (-0.5, 0, rule_h / 2)],
                   [(0, 1, 2, 3)], sc, loc=(0.0, 0.0, rule_z))
    rule.scale = (0.0, 1.0, 1.0)
    rmat, _ = fade_mat("M_RULE", RED, 1.0)
    rule.data.materials.append(rmat)
    rule.parent = lockup

    tc = bpy.data.curves.new("TAG", type='FONT')
    tc.body = "TEXAS TRIAL TRACKER"
    tc.font = bpy.data.fonts.load(FONT)
    tc.size = 56.0
    tc.space_character = 1.55
    tc.align_x, tc.align_y = 'CENTER', 'CENTER'
    tag = bpy.data.objects.new("TAG", tc)
    tag.rotation_euler = (math.radians(90), 0, 0)
    tag.location = (0.0, 0.0, rule_z - 46.0)
    sc.collection.objects.link(tag)
    tmat, tfac = fade_mat("M_TAG", MUTED)
    tc.materials.append(tmat)
    tag.parent = lockup

    return sc, cam, lockup, shake, letters, mats, star, home, rule, (tag, tmat, tfac)


# ---------------------------------------------------------------- animation
def animate(sc, cam, lockup, shake, letters, mats, star, home, rule, tagpack):
    # slow push-in over the whole piece
    key_prop(cam.data, "ortho_scale", -1,
             [(F_START, float(RES_X)), (F_END, RES_X * 0.93)], [EASE_INOUT])

    # letters: slide + fade + shear settle, staggered
    for ob, (mat, fac), (f0, f1) in zip(letters, mats, F_T_IN):
        x_rest = ob.location.x
        key_prop(ob, "location", 0,
                 [(F_START, x_rest - IN_FROM_PX), (f0, x_rest - IN_FROM_PX),
                  (f1, x_rest)], [None, EASE_ARRIVE])
        key_fac(mat, fac, [(F_START, 0.0), (f0, 0.0), (f0 + 6, 1.0)],
                [None, EASE_INOUT])
        kb = ob.data.shape_keys.key_blocks["OverShear"]
        key_prop(kb, "value", -1,
                 [(F_START, 1.0), (f0, 1.0), (f1 + 3, 0.0)],
                 [None, EASE_ARRIVE], fc_owner=ob.data.shape_keys)

    # the gavel: wind up (lift + tilt back), strike, squash
    T1 = letters[0]
    z0 = T1.location.z
    key_prop(T1, "location", 2, [
        (F_START, z0), (F_LIFT1_START, z0), (F_LIFT1_TOP, z0 + LIFT1_PX),
        (F_HIT1, z0), (F_LIFT2_START, z0), (F_LIFT2_TOP, z0 + LIFT2_PX),
        (F_HIT2, z0)],
        [None, EASE_LIFT, EASE_STRIKE, None, EASE_LIFT, EASE_STRIKE])
    key_prop(T1, "rotation_euler", 1, [
        (F_START, 0.0), (F_LIFT1_START, 0.0),
        (F_LIFT1_TOP, math.radians(TILT1_DEG)), (F_HIT1, 0.0),
        (F_LIFT2_START, 0.0), (F_LIFT2_TOP, math.radians(TILT2_DEG)),
        (F_HIT2, 0.0)],
        [None, EASE_LIFT, EASE_STRIKE, None, EASE_LIFT, EASE_STRIKE])
    for idx, squash in ((2, 0.86), (0, 1.07)):
        keys, eases = [(F_START, 1.0)], []
        for hit in (F_HIT1, F_HIT2):
            keys += [(hit, 1.0), (hit + 1, squash), (hit + 5, 1.0)]
            eases += [None, EASE_STRIKE, EASE_ARRIVE]   # hold, squash, recover
        key_prop(T1, "scale", idx, keys, eases)

    # frame jolt on each contact, smooth damped decay
    keys = [(F_START, 0.0)]
    for hit in (F_HIT1, F_HIT2):
        keys.append((hit, 0.0))
        for i, m in enumerate((-9.0, 5.0, -2.5, 1.0), start=1):
            keys.append((hit + i, m))
        keys.append((hit + 6, 0.0))
    for f, v in keys:
        shake.location.z = v
        shake.keyframe_insert("location", index=2, frame=f)

    # the star: one eased parameter drives path, arc, flip and spin
    rest_x, rest_z = r2w(STAR_REST_X, STAR_REST_Z, 0.0)
    hx, hz = home
    xs, zs, rx, ry = [], [], [], []
    n = F_STAR_LAND - F_HIT2
    for f in range(F_HIT2, F_STAR_LAND + 1):
        t = (f - F_HIT2) / n
        e = bezier_ease(t, 0.18, 0.72, 0.30, 1.0)
        xs.append((f, rest_x + (hx - rest_x) * e))
        zs.append((f, rest_z + (hz - rest_z) * e + 4 * e * (1 - e) * 250.0))
        rx.append((f, math.radians(STAR_LIE_DEG) * (1 - e)))
        ry.append((f, math.radians(360 * STAR_SPINS) * e))
    key_linear(star, "location", 0, [(F_START, rest_x)] + xs)
    key_linear(star, "location", 2, [(F_START, rest_z)] + zs)
    key_linear(star, "rotation_euler", 0, [(F_START, math.radians(STAR_LIE_DEG))] + rx)
    key_linear(star, "rotation_euler", 1, [(F_START, 0.0)] + ry)
    for c in (0, 2):   # hold at rest until struck (linear from f1 would drift)
        find_fc(star, "location", c).keyframe_points[0].interpolation = 'CONSTANT'
    for c in (0, 1):
        find_fc(star, "rotation_euler", c).keyframe_points[0].interpolation = 'CONSTANT'

    # landing pulse on the whole lockup
    for idx in (0, 2):
        key_prop(lockup, "scale", idx,
                 [(F_START, 1.0), (F_STAR_LAND, 1.0), (F_STAR_LAND + 3, 1.028),
                  (F_STAR_LAND + 12, 1.0)],
                 [None, EASE_OUT_QUART, EASE_INOUT])

    # rule draws out, tagline rises in
    key_prop(rule, "scale", 0,
             [(F_START, 0.0), (F_RULE[0], 0.0), (F_RULE[1], RULE_W)],
             [None, EASE_OUT_QUART])
    tag, tmat, tfac = tagpack
    tz = tag.location.z
    key_prop(tag, "location", 2,
             [(F_START, tz - 18.0), (F_TEXT[0], tz - 18.0), (F_TEXT[1], tz)],
             [None, EASE_OUT_QUART])
    key_fac(tmat, tfac, [(F_START, 0.0), (F_TEXT[0], 0.0), (F_TEXT[1], 1.0)],
            [None, EASE_INOUT])


def compositor(sc):
    """Grain (STING-SPEC 3.4 / capability 1.13), then an eased fade to black."""
    ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
    ng.interface.new_socket(name="Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    rl = ng.nodes.new("CompositorNodeRLayers")
    rl.scene = sc
    go = ng.nodes.new("NodeGroupOutput")

    def sock(node, ident, outputs=False):
        pool = node.outputs if outputs else node.inputs
        return [s for s in pool if s.identifier == ident][0]

    ic = ng.nodes.new("CompositorNodeImageCoordinates")
    ng.links.new(rl.outputs['Image'], ic.inputs['Image'])
    st = ng.nodes.new("CompositorNodeSceneTime")
    wn = ng.nodes.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = '4D'
    ng.links.new(ic.outputs['Pixel'], wn.inputs['Vector'])
    ng.links.new(st.outputs['Frame'], wn.inputs['W'])
    grain = ng.nodes.new("ShaderNodeMix")
    grain.data_type, grain.blend_type = 'RGBA', 'ADD'
    ng.links.new(rl.outputs['Image'], sock(grain, 'A_Color'))
    ng.links.new(wn.outputs['Color'], sock(grain, 'B_Color'))
    sock(grain, 'Factor_Float').default_value = 0.0015

    fade = ng.nodes.new("ShaderNodeMix")
    fade.data_type, fade.blend_type = 'RGBA', 'MIX'
    ng.links.new(sock(grain, 'Result_Color', outputs=True), sock(fade, 'A_Color'))
    sock(fade, 'B_Color').default_value = (0.0, 0.0, 0.0, 1.0)
    ng.links.new(sock(fade, 'Result_Color', outputs=True), go.inputs['Image'])
    sc.compositing_node_group = ng

    key_prop(sock(fade, 'Factor_Float'), "default_value", -1,
             [(F_START, 0.0), (F_HOLD_TO, 0.0), (F_FADE_TO, 1.0)],
             [None, EASE_INOUT], fc_owner=ng)


def render(sc):
    ims = sc.render.image_settings
    ims.color_management = 'OVERRIDE'
    ims.view_settings.view_transform = 'Standard'
    ims.view_settings.look = 'None'
    ims.media_type = 'IMAGE'
    ims.file_format = 'PNG'
    ims.color_mode = 'RGB'
    os.makedirs(SEQ, exist_ok=True)
    sc.render.filepath = os.path.join(SEQ, "v_")
    bpy.ops.render.render(animation=True)


def main():
    parts = build()
    animate(*parts)
    compositor(parts[0])
    render(parts[0])
    print("frames %d-%d @ %d fps = %.3f s -> %s" % (
        F_START, F_END, FPS, (F_END - F_START + 1) / FPS, SEQ))


main()
