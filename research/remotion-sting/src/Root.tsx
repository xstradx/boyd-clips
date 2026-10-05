import React from 'react';
import {Composition} from 'remotion';
import {Sting} from './Sting';
import {BigHit, Strikes, Swing, TOPPLE, Topple} from './Variants';
import {Board} from './Board';

const base = {durationInFrames: 90, fps: 30, width: 1920, height: 1080} as const;

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="TTT" component={Sting} {...base} />
    <Composition id="Swing" component={Swing} {...base} />
    <Composition id="Strikes" component={Strikes} {...base} />
    <Composition id="BigHit" component={BigHit} {...base} />
    <Composition id="Topple" component={Topple} {...base} durationInFrames={TOPPLE.frames} />
    <Composition id="Board" component={Board} {...base} durationInFrames={1} />
  </>
);
