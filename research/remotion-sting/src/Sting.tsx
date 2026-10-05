/**
 * TTT sting, Remotion build — a side-by-side against research/blender/sting_v3.py.
 *
 * Same mark geometry, colours and beat timing as v3 (so it reuses v3's audio
 * and the comparison is purely about the picture). What differs is how the
 * motion is made: spring physics for arrivals and the landing, damped
 * oscillation for the gavel's squash and the frame jolt, a per-letter masked
 * tagline reveal, and multi-sample camera motion blur.
 *
 * Frames here are 0-based; sting_v3.py's are 1-based (v3 f27 == frame 26).
 */
import React, {useEffect, useState} from 'react';
import {
  AbsoluteFill, Audio, Easing, cancelRender, continueRender, delayRender,
  interpolate, spring, staticFile, useCurrentFrame, useVideoConfig,
} from 'remotion';
import {CameraMotionBlur} from '@remotion/motion-blur';

// ---------------------------------------------------------------- brand
const GROUND = '#15181D';
const INK = '#F2EEE3';
const RED = '#D42B2B';
const MUTED = '#A8A49C';

// ---------------------------------------------------------------- timing
const T_IN = [[0, 9], [3, 12], [6, 15]] as const; // start, land
const LIFT1: [number, number, number] = [18, 23, 26]; // start, top, contact
const LIFT2: [number, number, number] = [28, 33, 36];
const STAR_LAND = 56;
const RULE: [number, number] = [57, 67];
const TEXT_START = 58;
const FADE: [number, number] = [77, 89];

// ---------------------------------------------------------------- mark geometry (STING-SPEC / sting_v3.py)
const rad = (d: number) => (d * Math.PI) / 180;
const K_REST = Math.tan(rad(9.08));
const K_START = 3 * K_REST;
const STEM_W = 123.0, BAR_W = 373.7, Z_BAR_BOT = 284.0, Z_BAR_TOP = 382.0;
const STEM_CX = [249.2, 646.2, 1043.2];
const STAR_CX = 1247.0, STAR_CZ = 364.5, STAR_R = 173.0;
const STAR_REST_X = 175.0, STAR_REST_Z = 44.0, STAR_LIE_DEG = 68;
const MARK_W = 680, MARK_DZ = 42;

const extent = (() => {
  const xs: number[] = [], zs: number[] = [];
  for (const cx of STEM_CX) {
    for (const [x, z] of [[cx - BAR_W / 2, Z_BAR_TOP], [cx + BAR_W / 2, Z_BAR_TOP],
      [cx - STEM_W / 2, 0], [cx + STEM_W / 2, 0]]) {
      xs.push(x - K_REST * z); zs.push(z);
    }
  }
  xs.push(STAR_CX - STAR_R * Math.sin(rad(72)), STAR_CX + STAR_R * Math.sin(rad(72)));
  zs.push(STAR_CZ - STAR_R * Math.cos(rad(36)), STAR_CZ + STAR_R);
  return {x0: Math.min(...xs), x1: Math.max(...xs), z0: Math.min(...zs), z1: Math.max(...zs)};
})();
const S = MARK_W / (extent.x1 - extent.x0);
const OFF_X = (extent.x0 + extent.x1) / 2, OFF_Z = (extent.z0 + extent.z1) / 2;
const CX = 960, CY = 540 - MARK_DZ;

/** mark space (x right, z up) -> screen px (y down) */
const toScreen = (x: number, z: number, K = K_REST) =>
  [CX + ((x - K * z) - OFF_X) * S, CY - (z - OFF_Z) * S] as const;
const MARK_BOTTOM_Y = CY - (extent.z0 - OFF_Z) * S;

/** one T as a path relative to its stem foot, sheared by K about the baseline */
const letterPath = (cx: number, K: number) => {
  const rects: [number, number, number, number][] = [
    [cx - STEM_W / 2, cx + STEM_W / 2, 0, Z_BAR_BOT],
    [cx - BAR_W / 2, cx + BAR_W / 2, Z_BAR_BOT, Z_BAR_TOP],
  ];
  return rects.map(([xl, xr, zb, zt]) => {
    const p = [[xl, zb], [xr, zb], [xr, zt], [xl, zt]]
      .map(([x, z]) => `${(((x - cx) - K * z) * S).toFixed(2)},${(-z * S).toFixed(2)}`);
    return `M${p.join('L')}Z`;
  }).join('');
};

const starPath = (() => {
  const rIn = STAR_R * Math.cos(rad(72)) / Math.cos(rad(36));
  const pts: string[] = [];
  for (let i = 0; i < 10; i++) {
    const a = rad(90 + i * 36), r = i % 2 === 0 ? STAR_R : rIn;
    pts.push(`${(r * Math.cos(a) * S).toFixed(2)},${(-r * Math.sin(a) * S).toFixed(2)}`);
  }
  return `M${pts.join('L')}Z`;
})();

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/** damped oscillation after an impact frame: 1 at contact, rings down */
const ring = (frame: number, hit: number, decay: number, freq: number) => {
  const t = frame - hit;
  return t < 0 ? 0 : Math.exp(-decay * t) * Math.cos(freq * t);
};

// ---------------------------------------------------------------- animated mark
const Mark: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  // gavel: wind up (lift + tilt back), accelerate into the block
  const gavel = (f: number) => {
    for (const [s, top, hit] of [LIFT1, LIFT2]) {
      const px = hit === LIFT1[2] ? 80 : 140;
      const tilt = hit === LIFT1[2] ? -7 : -11;
      if (f >= s && f <= top) {
        const p = interpolate(f, [s, top], [0, 1], {easing: Easing.out(Easing.cubic)});
        return {lift: px * p, tilt: tilt * p};
      }
      if (f > top && f <= hit) {
        const p = interpolate(f, [top, hit], [1, 0], {easing: Easing.in(Easing.quad)});
        return {lift: px * p, tilt: tilt * p};
      }
    }
    return {lift: 0, tilt: 0};
  };
  const g = gavel(frame);
  const squash = ring(frame, LIFT1[2], 0.45, 1.25) + ring(frame, LIFT2[2], 0.45, 1.25);

  // whole-mark jolt on each contact
  const jolt = 9 * (ring(frame, LIFT1[2], 0.55, 2.0) + ring(frame, LIFT2[2], 0.55, 2.0));

  // star: one eased parameter drives path, arc, flip and spin
  const [restX, restY] = toScreen(STAR_REST_X, STAR_REST_Z, 0);
  const [homeX, homeY] = toScreen(STAR_CX, STAR_CZ, 0);
  const e = interpolate(frame, [LIFT2[2], STAR_LAND], [0, 1],
    {...clamp, easing: Easing.bezier(0.18, 0.72, 0.3, 1)});
  const starX = restX + (homeX - restX) * e;
  const starY = restY + (homeY - restY) * e - 4 * e * (1 - e) * 250;
  const starSpin = 720 * e;
  const starFlat = Math.cos(rad(STAR_LIE_DEG * (1 - e)));
  const starIn = interpolate(frame, [0, 6], [0, 1], clamp);

  return (
    <g transform={`translate(0 ${jolt.toFixed(2)})`}>
      {STEM_CX.map((cx, i) => {
        const [s] = T_IN[i];
        const arrive = spring({frame: frame - s, fps, config: {damping: 18, stiffness: 140, mass: 0.7}});
        const dx = -120 * (1 - arrive);
        const opacity = interpolate(frame, [s, s + 6], [0, 1], {...clamp, easing: Easing.inOut(Easing.quad)});
        const shear = spring({frame: frame - s, fps, config: {damping: 16, stiffness: 110, mass: 0.8}});
        const K = K_START + (K_REST - K_START) * shear;
        const [fx, fy] = toScreen(cx, 0);
        const isGavel = i === 0;
        const lift = isGavel ? g.lift : 0;
        const tilt = isGavel ? g.tilt : 0;
        const sx = isGavel ? 1 + 0.07 * squash : 1;
        const sy = isGavel ? 1 - 0.14 * squash : 1;
        return (
          <path key={i} d={letterPath(cx, K)} fill={INK} opacity={opacity}
            transform={`translate(${(fx + dx).toFixed(2)} ${(fy - lift).toFixed(2)}) rotate(${tilt.toFixed(3)}) scale(${sx.toFixed(4)} ${sy.toFixed(4)})`} />
        );
      })}
      <path d={starPath} fill={RED} opacity={starIn}
        transform={`translate(${starX.toFixed(2)} ${starY.toFixed(2)}) rotate(${starSpin.toFixed(2)}) scale(1 ${starFlat.toFixed(4)})`} />
    </g>
  );
};

// ---------------------------------------------------------------- landing ring + lockup
const ImpactRing: React.FC = () => {
  const frame = useCurrentFrame();
  const [hx, hy] = toScreen(STAR_CX, STAR_CZ, 0);
  const p = interpolate(frame, [STAR_LAND, STAR_LAND + 14], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
  if (frame < STAR_LAND || p >= 1) return null;
  return <circle cx={hx} cy={hy + MARK_DZ * 0} r={60 + 170 * p} fill="none" stroke={RED}
    strokeWidth={4 * (1 - p) + 0.5} opacity={0.55 * (1 - p)} />;
};

const Tagline: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const text = 'TEXAS TRIAL TRACKER';
  const ruleW = 600 * interpolate(frame, RULE, [0, 1], {...clamp, easing: Easing.out(Easing.quad)});
  const ruleY = MARK_BOTTOM_Y + 44;
  return (
    <>
      <div style={{position: 'absolute', left: 960 - ruleW / 2, top: ruleY - 2.5, width: ruleW, height: 5, background: RED}} />
      <div style={{
        position: 'absolute', left: 0, width: 1920, top: ruleY + 22, height: 64, overflow: 'hidden',
        display: 'flex', justifyContent: 'center', fontFamily: 'Oswald', fontSize: 44,
        letterSpacing: '0.26em', color: MUTED, lineHeight: '64px', paddingLeft: '0.26em',
      }}>
        {text.split('').map((ch, i) => {
          const p = spring({frame: frame - TEXT_START - i * 0.4, fps, config: {damping: 22, stiffness: 240}});
          return (
            <span key={i} style={{display: 'inline-block', whiteSpace: 'pre',
              transform: `translateY(${(1 - p) * 64}px)`, opacity: p}}>{ch}</span>
          );
        })}
      </div>
    </>
  );
};

const Grain: React.FC = () => {
  const frame = useCurrentFrame();
  return (
    <svg width={1920} height={1080} style={{position: 'absolute', inset: 0, opacity: 0.025, mixBlendMode: 'screen'}}>
      <filter id={`n${frame}`}>
        <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves={2} seed={frame} stitchTiles="stitch" />
        <feColorMatrix type="saturate" values="0" />
      </filter>
      <rect width="100%" height="100%" filter={`url(#n${frame})`} />
    </svg>
  );
};

// ---------------------------------------------------------------- scene
const useFont = () => {
  const [handle] = useState(() => delayRender('Oswald'));
  useEffect(() => {
    const f = new FontFace('Oswald', `url(${staticFile('Oswald-Medium.ttf')})`);
    f.load().then((loaded) => {
      document.fonts.add(loaded);
      continueRender(handle);
    }).catch((err) => cancelRender(err));
  }, [handle]);
};

export const Sting: React.FC = () => {
  useFont();
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const push = interpolate(frame, [0, 89], [1, 1.075], {easing: Easing.inOut(Easing.quad)});
  const pulse = spring({frame: frame - STAR_LAND, fps, config: {damping: 9, stiffness: 180, mass: 0.6}});
  const bump = frame < STAR_LAND ? 0 : 0.028 * Math.sin(Math.PI * Math.min(1, pulse)) * Math.exp(-(frame - STAR_LAND) / 10);
  const fade = interpolate(frame, FADE, [0, 1], {...clamp, easing: Easing.inOut(Easing.cubic)});

  return (
    <AbsoluteFill style={{background: GROUND}}>
      <AbsoluteFill style={{transform: `scale(${push * (1 + bump)})`, transformOrigin: '960px 560px'}}>
        <CameraMotionBlur shutterAngle={180} samples={10}>
          <AbsoluteFill>
            <svg width={1920} height={1080} style={{position: 'absolute', inset: 0}}>
              <Mark />
              <ImpactRing />
            </svg>
            <Tagline />
          </AbsoluteFill>
        </CameraMotionBlur>
      </AbsoluteFill>
      <Grain />
      <AbsoluteFill style={{background: '#000', opacity: fade}} />
      <Audio src={staticFile('sting_v3.wav')} />
    </AbsoluteFill>
  );
};
