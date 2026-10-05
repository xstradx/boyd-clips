/**
 * Impact-moment board: four ways the gavel T could hit the star, as stills,
 * so Nathan can point at one ("i dont like how and where it hits").
 */
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {BAR_HALF, BAR_THICK, GROUND, GROUND_Y, INK, K_REST, Letter, STAR_HOME, Star, T_H, footOf} from './common';

const Panel: React.FC<{n: number; label: string; children: React.ReactNode}> = ({n, label, children}) => (
  <div style={{position: 'relative', width: 960, height: 540, overflow: 'hidden', background: GROUND,
    outline: '2px solid #2a2f37'}}>
    <svg viewBox="0 0 1920 1080" width={960} height={540}>{children}</svg>
    <div style={{position: 'absolute', left: 24, top: 18, color: INK, fontFamily: 'Arial', fontWeight: 700, fontSize: 30}}>
      {n}. {label}</div>
  </div>
);

const lines = (x: number, y: number) => (
  <g stroke={INK} strokeWidth={6} strokeLinecap="round" opacity={0.8}>
    {[-150, -115, -65, -30].map((a, i) => {
      const r = (a * Math.PI) / 180;
      return <line key={i} x1={x + Math.cos(r) * 110} y1={y + Math.sin(r) * 110}
        x2={x + Math.cos(r) * 160} y2={y + Math.sin(r) * 160} />;
    })}
  </g>
);

export const Board: React.FC = () => {
  const [f0x] = footOf(0);
  const [f2x] = footOf(2);
  const starFloor = GROUND_Y - 12;
  const slotX = STAR_HOME[0];
  return (
    <AbsoluteFill style={{background: '#000', flexDirection: 'row', flexWrap: 'wrap'}}>
      {/* 1: what it does now */}
      <Panel n={1} label="NOW: side swing, off to the left">
        <Letter i={0} pose={{rot: -90, y: -(BAR_HALF + 16), K: 0}} />
        <Star x={f0x - (T_H - BAR_THICK / 2)} y={starFloor} flat={0.23} sx={1.15} />
      </Panel>
      {/* 2: the T flips upside down and slams the whole crossbar flat onto the star, centre stage */}
      <Panel n={2} label="FLAT SLAM: whole crossbar, centre">
        <g transform={`translate(${960 - f0x} 0)`}>
          <Letter i={0} pose={{rot: 180, y: -(T_H + 22), K: 0, sy: 0.9}} />
        </g>
        <Star x={960} y={starFloor} flat={0.2} sx={1.25} />
        {lines(960, starFloor)}
      </Panel>
      {/* 3: word already built minus T1; the gavel comes in from the right and hits the star in its own slot */}
      <Panel n={3} label="AT THE STAR'S SPOT: swing from the right">
        <Letter i={1} pose={{}} />
        <Letter i={2} pose={{}} />
        <g transform={`translate(${slotX + (T_H - BAR_THICK / 2) - f0x + 40} 0)`}>
          <Letter i={0} pose={{rot: -90, y: -(BAR_HALF + 16), K: 0}} />
        </g>
        <Star x={slotX + 40} y={starFloor} flat={0.23} sx={1.15} />
        {lines(slotX + 40, starFloor)}
      </Panel>
      {/* 4: T1 comes straight down and stomps the star at its own spot in the word */}
      <Panel n={4} label="STOMP: T drops straight down on it">
        <Letter i={0} pose={{y: -14, sx: 1.08, sy: 0.86, K: K_REST}} />
        <Letter i={1} pose={{}} />
        <Letter i={2} pose={{}} />
        <Star x={f0x} y={starFloor + 4} flat={0.2} sx={1.35} />
        {lines(f0x, starFloor)}
      </Panel>
    </AbsoluteFill>
  );
};
