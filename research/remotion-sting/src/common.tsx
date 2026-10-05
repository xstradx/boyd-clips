/**
 * Shared pieces for the TTT intro variants: the mark's geometry (same numbers
 * as sting_v3.py / STING-SPEC), a letter and star renderer, and the common
 * frame (ground, push-in, landing pulse + ring, rule + tagline, grain, fade,
 * audio). Each variant only decides how the Ts and the star move.
 */
import React, {useEffect, useState} from 'react';
import {
  AbsoluteFill, Audio, Easing, cancelRender, continueRender, delayRender,
  interpolate, spring, staticFile, useCurrentFrame, useVideoConfig,
} from 'remotion';
import {CameraMotionBlur} from '@remotion/motion-blur';

export const GROUND = '#15181D';
export const INK = '#F2EEE3';
export const RED = '#D42B2B';
export const MUTED = '#A8A49C';

export const rad = (d: number) => (d * Math.PI) / 180;
export const K_REST = Math.tan(rad(9.08));
export const K_START = 3 * K_REST;
const STEM_W = 123.0, BAR_W = 373.7, Z_BAR_BOT = 284.0, Z_BAR_TOP = 382.0;
export const STEM_CX = [249.2, 646.2, 1043.2];
const STAR_CX = 1247.0, STAR_CZ = 364.5, STAR_R = 173.0;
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
export const S = MARK_W / (extent.x1 - extent.x0);
const OFF_X = (extent.x0 + extent.x1) / 2, OFF_Z = (extent.z0 + extent.z1) / 2;
const CX = 960, CY = 540 - MARK_DZ;

export const toScreen = (x: number, z: number, K = K_REST) =>
  [CX + ((x - K * z) - OFF_X) * S, CY - (z - OFF_Z) * S] as const;
export const GROUND_Y = toScreen(0, 0)[1];            // screen y of the stems' feet
export const T_H = Z_BAR_TOP * S;                     // letter height, px
export const BAR_HALF = (BAR_W / 2) * S;              // half the crossbar width, px
export const BAR_THICK = (Z_BAR_TOP - Z_BAR_BOT) * S;
export const STAR_R_PX = STAR_R * S;
export const STAR_HOME = toScreen(STAR_CX, STAR_CZ, 0);
export const footOf = (i: number) => toScreen(STEM_CX[i], 0);

/**
 * Crossbar corners of letter i relative to its stem foot, in screen px
 * (y down), for shear K. Used to find where a toppling T first touches down.
 */
export const crossbarCorners = (K = K_REST) =>
  [[-BAR_W / 2, Z_BAR_BOT], [BAR_W / 2, Z_BAR_BOT], [BAR_W / 2, Z_BAR_TOP], [-BAR_W / 2, Z_BAR_TOP]]
    .map(([x, z]) => [(x - K * z) * S, -z * S] as const);
export const STEM_HALF = (STEM_W / 2) * S;

export const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/** damped oscillation after an impact: 1 at contact, rings down */
export const ringDown = (frame: number, hit: number, decay: number, freq: number) => {
  const t = frame - hit;
  return t < 0 ? 0 : Math.exp(-decay * t) * Math.cos(freq * t);
};

/** squash-and-recover after one or more impacts (sum of ring-downs) */
export const squashAt = (frame: number, hits: number[]) =>
  hits.reduce((a, h) => a + ringDown(frame, h, 0.45, 1.25), 0);

/** vertical frame jolt, px */
export const joltAt = (frame: number, hits: number[], amp = 9) =>
  hits.reduce((a, h) => a + amp * ringDown(frame, h, 0.55, 2.0), 0);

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

export type LetterPose = {
  x?: number; y?: number;     // offset from the letter's rest foot, px
  rot?: number;               // degrees, about the stem foot (+ = clockwise)
  sx?: number; sy?: number;   // squash, about the stem foot
  K?: number;                 // shear
  opacity?: number;
};

export const Letter: React.FC<{i: number; pose: LetterPose}> = ({i, pose}) => {
  const [fx, fy] = footOf(i);
  const {x = 0, y = 0, rot = 0, sx = 1, sy = 1, K = K_REST, opacity = 1} = pose;
  return (
    <path d={letterPath(STEM_CX[i], K)} fill={INK} opacity={opacity}
      transform={`translate(${(fx + x).toFixed(2)} ${(fy + y).toFixed(2)}) rotate(${rot.toFixed(3)}) scale(${sx.toFixed(4)} ${sy.toFixed(4)})`} />
  );
};

/** star at an absolute screen position; `flat` = vertical scale (1 = facing camera) */
export const Star: React.FC<{x: number; y: number; rot?: number; flat?: number; sx?: number; opacity?: number}> =
  ({x, y, rot = 0, flat = 1, sx = 1, opacity = 1}) => (
    <path d={starPath} fill={RED} opacity={opacity}
      transform={`translate(${x.toFixed(2)} ${y.toFixed(2)}) rotate(${rot.toFixed(2)}) scale(${sx.toFixed(4)} ${flat.toFixed(4)})`} />
  );

// ---------------------------------------------------------------- the shared frame
const ImpactRing: React.FC<{at: number}> = ({at}) => {
  const frame = useCurrentFrame();
  const p = interpolate(frame, [at, at + 14], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
  if (frame < at || p >= 1) return null;
  return <circle cx={STAR_HOME[0]} cy={STAR_HOME[1]} r={60 + 170 * p} fill="none" stroke={RED}
    strokeWidth={4 * (1 - p) + 0.5} opacity={0.55 * (1 - p)} />;
};

const Tagline: React.FC<{start: number}> = ({start}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const text = 'TEXAS TRIAL TRACKER';
  const ruleW = 600 * interpolate(frame, [start - 1, start + 9], [0, 1], {...clamp, easing: Easing.out(Easing.quad)});
  const ruleY = GROUND_Y + 44;
  return (
    <>
      <div style={{position: 'absolute', left: 960 - ruleW / 2, top: ruleY - 2.5, width: ruleW, height: 5, background: RED}} />
      <div style={{
        position: 'absolute', left: 0, width: 1920, top: ruleY + 22, height: 64, overflow: 'hidden',
        display: 'flex', justifyContent: 'center', fontFamily: 'Oswald', fontSize: 44,
        letterSpacing: '0.26em', color: MUTED, lineHeight: '64px', paddingLeft: '0.26em',
      }}>
        {text.split('').map((ch, i) => {
          const p = spring({frame: frame - start - 1 - i * 0.4, fps, config: {damping: 22, stiffness: 240}});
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

/**
 * Everything around the mark. `starLand` drives the pulse, ring and tagline;
 * `jolt` is the per-frame vertical shake the variant computes from its hits.
 */
export const StingFrame: React.FC<{
  starLand: number; audio: string; jolt?: number; ring?: boolean; children: React.ReactNode;
}> = ({starLand, audio, jolt = 0, ring = true, children}) => {
  useFont();
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const push = interpolate(frame, [0, durationInFrames - 1], [1, 1.075], {easing: Easing.inOut(Easing.quad)});
  const pulse = spring({frame: frame - starLand, fps, config: {damping: 9, stiffness: 180, mass: 0.6}});
  const bump = frame < starLand ? 0
    : 0.028 * Math.sin(Math.PI * Math.min(1, pulse)) * Math.exp(-(frame - starLand) / 10);
  const fade = interpolate(frame, [durationInFrames - 13, durationInFrames - 1], [0, 1],
    {...clamp, easing: Easing.inOut(Easing.cubic)});
  return (
    <AbsoluteFill style={{background: GROUND}}>
      <AbsoluteFill style={{transform: `scale(${push * (1 + bump)})`, transformOrigin: '960px 560px'}}>
        <CameraMotionBlur shutterAngle={180} samples={10}>
          <AbsoluteFill>
            <svg width={1920} height={1080} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
              <g transform={`translate(0 ${jolt.toFixed(2)})`}>{children}</g>
              {ring ? <ImpactRing at={starLand} /> : null}
            </svg>
            <Tagline start={starLand + 2} />
          </AbsoluteFill>
        </CameraMotionBlur>
      </AbsoluteFill>
      <Grain />
      <AbsoluteFill style={{background: '#000', opacity: fade}} />
      <Audio src={staticFile(audio)} />
    </AbsoluteFill>
  );
};

export {Easing, interpolate, spring};
