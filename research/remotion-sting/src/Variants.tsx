/**
 * Three takes on the TTT intro. Nathan, 2026-09-28: keeps "the t being the
 * gavel and the star going into place", wants to see different animations.
 * All three share the ending (StingFrame); each owns only the T/star motion.
 * Hit frames here must match the cue sheets in build_variant_audio.py.
 */
import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {
  BAR_HALF, BAR_THICK, Easing, GROUND_Y, K_REST, K_START, Letter, STAR_HOME, STAR_R_PX, STEM_HALF, Star,
  StingFrame, T_H, clamp, crossbarCorners, footOf, interpolate, joltAt, rad, spring, squashAt,
} from './common';

const STAR_FLAT = 0.35;                                    // lying star's vertical scale
const STAR_LIE_H = 2 * STAR_R_PX * STAR_FLAT * 0.9;       // its height on the ground, px
const STAR_TIP = STAR_R_PX * Math.sin(rad(72)) * 0.85;     // centre -> right tip, slightly under the bar

// ============================================================ 1. SWING
// The T IS a gavel: stem = handle, crossbar = head. Turned on its side it
// swings down onto the star twice, the star launches, and the gavel stands up
// into its place in the word while the other two Ts drop in.
// Nathan, 2026-09-28: "i want the t to go left instead of right" -> DIR = -1:
// the head comes down to the LEFT of the letter and the star crosses the word.
export const SWING = {hits: [20, 30], land: 54};
const DIR = -1;   // -1 = gavel falls to the left, 1 = to the right

export const Swing: React.FC = () => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const [h1, h2] = SWING.hits;
  const [fx] = footOf(0);

  // gavel angle: 0 = upright letter, 90 = lying on its side, head down on the star
  // (authored for DIR = 1, mirrored below)
  let rot: number;
  if (f < 10) rot = 30;
  else if (f <= 16) rot = interpolate(f, [10, 16], [30, 8], {easing: Easing.out(Easing.cubic)});
  else if (f <= h1) rot = interpolate(f, [16, h1], [8, 90], {easing: Easing.in(Easing.cubic)});
  else if (f <= 25) rot = interpolate(f, [h1, 25], [90, 52], {easing: Easing.out(Easing.cubic)});
  else if (f <= h2) rot = interpolate(f, [25, h2], [52, 90], {easing: Easing.in(Easing.cubic)});
  else {
    const up = spring({frame: f - (h2 + 3), fps, config: {damping: 13, stiffness: 120, mass: 0.8}});
    rot = 90 * (1 - up);
  }
  const standing = f > h2 ? 1 - rot / 90 : 0;
  const lift = (BAR_HALF + 16) * Math.sin(rad(Math.max(0, rot)));
  rot *= DIR;
  const sq = squashAt(f, SWING.hits);
  const t1 = {
    rot, y: -lift, K: K_REST * standing,
    sx: 1 - 0.06 * sq, sy: 1 + 0.03 * sq,           // the head squashes along the handle
    opacity: interpolate(f, [0, 8], [0, 1], clamp),
  };

  // the other two drop in once the gavel is standing
  const drop = (i: number, s: number) => {
    const p = spring({frame: f - s, fps, config: {damping: 16, stiffness: 150, mass: 0.7}});
    return {y: -70 * (1 - p), opacity: interpolate(f, [s, s + 5], [0, 1], clamp),
      K: K_START + (K_REST - K_START) * p};
  };

  // star: lying under the head's strike point, squashed by each blow, then launched
  const restX = fx + DIR * (T_H - BAR_THICK / 2);
  const restY = GROUND_Y - 12;
  const e = interpolate(f, [h2, SWING.land], [0, 1], {...clamp, easing: Easing.bezier(0.18, 0.72, 0.3, 1)});
  const crush = f <= h2 ? 0.35 - 0.12 * Math.max(0, squashAt(f, [h1])) : 0.35;
  const star = {
    x: restX + (STAR_HOME[0] - restX) * e,
    y: restY + (STAR_HOME[1] - restY) * e - 4 * e * (1 - e) * (DIR < 0 ? 340 : 300),
    rot: 720 * e,
    flat: crush + (1 - crush) * e,
    sx: f <= h2 ? 1 + 0.15 * Math.max(0, squashAt(f, [h1])) : 1,
    opacity: interpolate(f, [0, 8], [0, 1], clamp),
  };

  return (
    <StingFrame starLand={SWING.land} audio="swing.wav" jolt={joltAt(f, SWING.hits)}>
      <Letter i={1} pose={drop(1, 36)} />
      <Letter i={2} pose={drop(2, 40)} />
      <Star {...star} />
      <Letter i={0} pose={t1} />
    </StingFrame>
  );
};

// ============================================================ 2. THREE STRIKES
// Every T is a gavel blow: each swings down from above and slams into place,
// bang - bang - BANG, one judge's-gavel beat apart. The star, lying where it
// belongs, hops on the first two and is launched into place by the third.
export const STRIKES = {hits: [14, 24, 34], land: 47};

export const Strikes: React.FC = () => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const hits = STRIKES.hits;

  const slam = (i: number) => {
    const h = hits[i];
    const p = interpolate(f, [h - 8, h], [0, 1], {...clamp, easing: Easing.in(Easing.cubic)});
    const sq = squashAt(f, [h]);
    return {
      y: -340 * (1 - p), rot: -24 * (1 - p),
      sx: 1 + 0.07 * sq, sy: 1 - 0.14 * sq,
      K: K_START + (K_REST - K_START) * p,
      opacity: interpolate(f, [h - 8, h - 5], [0, 1], clamp),
    };
  };

  const hop = (h: number) => {
    const t = f - h;
    return t < 0 || t > 6 ? 0 : 16 * Math.sin((Math.PI * t) / 6);
  };
  const launch = spring({frame: f - hits[2], fps, config: {damping: 11, stiffness: 130, mass: 0.6}});
  const restY = GROUND_Y - 12;
  const star = {
    x: STAR_HOME[0],
    y: restY + (STAR_HOME[1] - restY) * launch - hop(hits[0]) - hop(hits[1]),
    rot: 360 * launch,
    flat: 0.3 + 0.7 * Math.min(1, launch),
    opacity: interpolate(f, [0, 8], [0, 1], clamp),
  };
  const jolt = joltAt(f, hits.slice(0, 2), 7) + joltAt(f, [hits[2]], 12);

  return (
    <StingFrame starLand={STRIKES.land} audio="strikes.wav" jolt={jolt}>
      <Star {...star} />
      {[0, 1, 2].map((i) => <Letter key={i} i={i} pose={slam(i)} />)}
    </StingFrame>
  );
};

// ============================================================ 3. BIG HIT
// One strike, made heavy: the word assembles, the first T winds all the way
// up and hangs, then comes down once. The star rockets off the top of the
// frame and falls back into its slot.
export const BIGHIT = {hit: 39, land: 60};

export const BigHit: React.FC = () => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const h = BIGHIT.hit;

  const arrive = (i: number) => {
    const s = i * 3;
    const p = spring({frame: f - s, fps, config: {damping: 18, stiffness: 150, mass: 0.7}});
    return {x: -110 * (1 - p), K: K_START + (K_REST - K_START) * p,
      opacity: interpolate(f, [s, s + 6], [0, 1], clamp)};
  };

  // gavel: dip (anticipation), long rise, hang, one fast blow
  let y = 0, rot = 0;
  if (f >= 14 && f < 18) {
    const p = interpolate(f, [14, 18], [0, 1], {easing: Easing.inOut(Easing.quad)});
    y = 10 * p;
  } else if (f >= 18 && f < 32) {
    const p = interpolate(f, [18, 32], [0, 1], {easing: Easing.out(Easing.cubic)});
    y = 10 - 250 * p; rot = -14 * p;
  } else if (f >= 32 && f < 36) {
    const p = interpolate(f, [32, 36], [0, 1]);
    y = -240 - 8 * p; rot = -14 - 1 * p;
  } else if (f >= 36 && f <= h) {
    const p = interpolate(f, [36, h], [0, 1], {easing: Easing.in(Easing.quad)});
    y = -248 * (1 - p); rot = -15 * (1 - p);
  }
  const pre = f >= 14 && f < 18 ? interpolate(f, [14, 18], [0, 1]) : 0;
  const sq = squashAt(f, [h]) * 1.4;
  const t1 = {...arrive(0), y, rot, sx: 1 + 0.07 * sq + 0.03 * pre, sy: 1 - 0.14 * sq - 0.06 * pre};

  // star: lying left of the first T, launched off the top, falls into place
  const restX = footOf(0)[0] - 150, restY = GROUND_Y - 12;
  const ex = interpolate(f, [h, BIGHIT.land], [0, 1], {...clamp, easing: Easing.inOut(Easing.cubic)});
  const up = interpolate(f, [h, h + 10], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
  const fall = interpolate(f, [h + 11, BIGHIT.land], [0, 1], {...clamp, easing: Easing.bezier(0.5, 0, 0.2, 1)});
  const TOP = -160;
  const sy = f <= h + 10 ? restY + (TOP - restY) * up : TOP + (STAR_HOME[1] - TOP) * fall;
  const star = {
    x: restX + (STAR_HOME[0] - restX) * ex,
    y: sy,
    rot: 1080 * interpolate(f, [h, BIGHIT.land], [0, 1], {...clamp, easing: Easing.out(Easing.quad)}),
    flat: 0.37 + 0.63 * interpolate(f, [h, h + 6], [0, 1], clamp),
    opacity: interpolate(f, [0, 8], [0, 1], clamp),
  };

  return (
    <StingFrame starLand={BIGHIT.land} audio="bighit.wav" jolt={joltAt(f, [h], 18)}>
      <Star {...star} />
      <Letter i={1} pose={arrive(1)} />
      <Letter i={2} pose={arrive(2)} />
      <Letter i={0} pose={t1} />
    </StingFrame>
  );
};

// ============================================================ 4. TOPPLE
// Nathan, 2026-09-28: "the t should already be in its correct spot and just
// fall over hit and then back to normal and at the right edge of the star ...
// it would hit the star on the right so it starts spinning then ends up on the
// right". The word builds; the first T tips over to the LEFT about the outer
// corner of its foot, its crossbar comes down on the star's right tip, the star
// flips up spinning and arcs over the word into its slot, and the T springs
// back upright.
// Nathan, 2026-09-28: "i like it to be double tho" -> two blows, 10 frames
// apart like the real double-strike recording (gavel_2blow, 325 ms): the first
// squashes the star and makes it hop, the T rebounds partway up, the second
// launches it.
export const TOPPLE = {hits: [30, 40], land: 64, frames: 96};

/** the angle (deg, leaning left) at which the tipping T's crossbar first touches
 * the ground, and where (screen x), pivoting on the left corner of its foot. */
const toppleContact = (() => {
  const [fx] = footOf(0);
  const px = -STEM_HALF;                         // pivot, relative to the foot centre
  for (let a = 0; a <= 90; a += 0.05) {
    const r = rad(a);
    for (const [x, y] of crossbarCorners(K_REST)) {
      const dx = x - px, dy = y;
      // rotate counter-clockwise on screen (lean left) about the pivot
      const ry = -dx * Math.sin(r) + dy * Math.cos(r);
      if (ry >= -STAR_LIE_H) {
        const rx = dx * Math.cos(r) + dy * Math.sin(r);
        return {angle: a, x: fx + px + rx};
      }
    }
  }
  return {angle: 60, x: fx - 160};
})();

export const Topple: React.FC = () => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const [h1, h2] = TOPPLE.hits;
  const A = toppleContact.angle + 3;     // 3 deg into the star

  const arrive = (i: number) => {
    const s = i * 3;
    const p = spring({frame: f - s, fps, config: {damping: 18, stiffness: 150, mass: 0.7}});
    return {x: -110 * (1 - p), K: K_START + (K_REST - K_START) * p,
      opacity: interpolate(f, [s, s + 6], [0, 1], clamp)};
  };

  // lean: rock back right, tip over left (hit 1), rebound partway, fall again
  // (hit 2), hold 2 frames on the star, spring back upright
  let lean: number;
  if (f < 16) lean = 0;
  else if (f <= 22) lean = interpolate(f, [16, 22], [0, -5], {easing: Easing.inOut(Easing.quad)});
  else if (f <= h1) lean = interpolate(f, [22, h1], [-5, A], {easing: Easing.in(Easing.cubic)});
  else if (f <= h1 + 5) lean = interpolate(f, [h1, h1 + 5], [A, A - 28], {easing: Easing.out(Easing.cubic)});
  else if (f <= h2) lean = interpolate(f, [h1 + 5, h2], [A - 28, A], {easing: Easing.in(Easing.cubic)});
  else {
    const back = spring({frame: f - (h2 + 2), fps, config: {damping: 11, stiffness: 110, mass: 0.8}});
    lean = A * (1 - back);
  }
  const [fx, fy] = footOf(0);
  const pivotX = fx - STEM_HALF;
  const sq = squashAt(f, [h1, h2]);

  // star: lying left of the T, right tip under the contact point
  const restX = toppleContact.x - STAR_TIP;
  const restY = GROUND_Y - STAR_LIE_H / 2;
  // each blow squashes it flat for 2 frames; the first makes it hop in place,
  // the second pops it off
  const pressAt = (h: number) => (f >= h && f <= h + 1 ? 1 : f === h + 2 ? 0.5 : 0);
  const press = pressAt(h1) + pressAt(h2);
  const t = f - (h1 + 2);
  const hop = t >= 0 && t <= 6 ? 26 * Math.sin((Math.PI * t) / 6) : 0;
  const e = interpolate(f, [h2 + 1, TOPPLE.land], [0, 1], {...clamp, easing: Easing.bezier(0.2, 0.7, 0.3, 1)});
  const star = {
    x: restX + (STAR_HOME[0] - restX) * e,
    y: restY - hop + (STAR_HOME[1] - restY) * e - 4 * e * (1 - e) * 360,
    // pressed on its right side: tilts clockwise; the hop kicks it a little
    rot: 14 * press - 12 * Math.sin((Math.PI * Math.max(0, Math.min(6, t))) / 6) * (f < h2 ? 1 : 0) + 720 * e,
    flat: (STAR_FLAT - 0.12 * press) + (1 - STAR_FLAT) * e,
    sx: 1 + 0.12 * press,
    opacity: interpolate(f, [0, 8], [0, 1], clamp),
  };

  return (
    <StingFrame starLand={TOPPLE.land} audio="topple.wav" jolt={joltAt(f, [h1], 9) + joltAt(f, [h2], 12)}>
      <Star {...star} />
      <Letter i={1} pose={arrive(1)} />
      <Letter i={2} pose={arrive(2)} />
      <g transform={`rotate(${(-lean).toFixed(3)} ${pivotX.toFixed(2)} ${fy.toFixed(2)})`}>
        <Letter i={0} pose={{...arrive(0), sx: 1 + 0.05 * sq, sy: 1 - 0.08 * sq}} />
      </g>
    </StingFrame>
  );
};
