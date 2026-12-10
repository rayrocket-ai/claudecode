import React from 'react';
import {AbsoluteFill, interpolate, Sequence, useCurrentFrame, useVideoConfig} from 'remotion';
import {CLAMP, clamp01, power3InOut} from '../ease';
import {Backdrop} from './Backdrop';
import {DEFAULT_RX, DEFAULT_RZ, DEFAULT_W, MONO, nodeGeometry, Part} from './parts';
import {stateAt, THREE_D} from './state';
import type {AnimateProps, Comp, MotionScene, State} from './types';

// An animated explainer (core/animate.py). Each scene is a stage: a camera
// that moves for the whole scene, components placed in 3D, beams between
// them, and a timeline of moves already resolved to frames. Scenes overlap by
// a few frames so one hands over to the next instead of cutting.

const OVERLAP = 6;

const camera = (kind: string, p: number): string => {
  const e = power3InOut(p);
  switch (kind) {
    case 'push':
      return `scale(${1 + 0.12 * e})`;
    case 'pull':
      return `scale(${1.14 - 0.14 * e})`;
    case 'orbit':
      return `rotateX(${6}deg) rotateY(${-12 + 24 * e}deg) scale(1.04)`;
    case 'pan':
      return `translateX(${(0.05 - 0.1 * e) * 100}%) scale(1.08)`;
    case 'tilt':
      return `rotateX(${16 - 14 * e}deg) scale(1.05)`;
    case 'rise':
      return `translateY(${(0.05 - 0.08 * e) * 100}%) scale(1.06)`;
    default:
      return 'none';
  }
};

const centre = (c: Comp, W: number, H: number) => ({x: (c.x ?? 0.5) * W, y: (c.y ?? 0.5) * H});

const Beam: React.FC<{a: {x: number; y: number}; b: {x: number; y: number}; s: State; accent: string; seed: number}> = ({a, b, s, accent, seed}) => {
  const len = Math.hypot(b.x - a.x, b.y - a.y);
  const drawn = Math.min(s.draw, s.opacity > 0 ? 1 : 0);
  const pulse = s.connect > 0 && s.connect < 1 ? (s.connect * 2 + seed * 0.13) % 1 : -1;
  const ex = a.x + (b.x - a.x) * drawn;
  const ey = a.y + (b.y - a.y) * drawn;
  return (
    <g opacity={s.opacity}>
      <line x1={a.x} y1={a.y} x2={ex} y2={ey} stroke={accent} strokeWidth={4 + 3 * s.glow} strokeOpacity={0.75}
        style={{filter: `drop-shadow(0 0 8px ${accent})`}} />
      {pulse >= 0 && len > 0 ? (
        <circle cx={a.x + (b.x - a.x) * pulse} cy={a.y + (b.y - a.y) * pulse} r={11} fill="#fff" style={{filter: `drop-shadow(0 0 14px ${accent})`}} />
      ) : null}
      {s.connect >= 1 ? <circle cx={b.x} cy={b.y} r={9} fill={accent} /> : null}
    </g>
  );
};

const Stage: React.FC<{scene: MotionScene; theme: string; accent: string}> = ({scene, theme, accent}) => {
  const frame = useCurrentFrame() - OVERLAP;
  const {width: W, height: H} = useVideoConfig();
  const byId = Object.fromEntries(scene.components.map((c) => [c.id, c]));
  const states = Object.fromEntries(scene.components.map((c) => [c.id, stateAt(c, scene.actions, frame, W)]));
  const fadeIn = interpolate(frame, [-OVERLAP, 0], [0, 1], CLAMP);
  const fadeOut = interpolate(frame, [scene.duration, scene.duration + OVERLAP], [1, 0], CLAMP);
  const cam = camera(scene.camera, clamp01(frame / Math.max(1, scene.duration)));

  const beams: React.ReactNode[] = [];
  scene.components.forEach((c, i) => {
    const s = states[c.id];
    if (!s.visible) return;
    if (c.kind === 'beam' && c.from && c.to && byId[c.from] && byId[c.to]) {
      beams.push(<Beam key={c.id} a={centre(byId[c.from], W, H)} b={centre(byId[c.to], W, H)} s={s} accent={accent} seed={i} />);
    }
    if (c.kind === 'nodes' && c.to && byId[c.to]) {
      const g = nodeGeometry(c, (c.w ?? DEFAULT_W.nodes) * W);
      const o = centre(c, W, H);
      const t = centre(byId[c.to], W, H);
      g.centres.forEach((p, k) => {
        const ns = {...s, draw: s.connect > 0 ? 1 : 0, connect: s.connect};
        if (s.connect > 0) beams.push(<Beam key={`${c.id}-${k}`} a={{x: o.x + p.x * s.scale, y: o.y + p.y * s.scale}} b={t} s={ns} accent={accent} seed={k} />);
      });
    }
  });

  const results = scene.actions
    .filter((a) => a.result && frame >= a.from && byId[a.target])
    .map((a, i) => {
      const c = byId[a.target];
      const p = clamp01((frame - a.from) / 8);
      const pos = centre(c, W, H);
      return (
        <div key={i} style={{position: 'absolute', left: pos.x, top: pos.y + H * 0.1 + i * 70, transform: `translate(-50%,-50%) scale(${0.6 + 0.4 * p})`,
          opacity: p, padding: '12px 26px', borderRadius: 12, background: accent, color: '#111', fontFamily: MONO, fontWeight: 800, fontSize: 38,
          whiteSpace: 'nowrap', boxShadow: '0 12px 30px rgba(0,0,0,.4)'}}>
          {a.result}
        </div>
      );
    });

  return (
    <AbsoluteFill style={{opacity: Math.min(fadeIn, fadeOut)}}>
      <Backdrop theme={theme} accent={accent} />
      <AbsoluteFill style={{perspective: 2400, perspectiveOrigin: '50% 40%'}}>
        <AbsoluteFill style={{transformStyle: 'preserve-3d', transform: cam}}>
          <svg width={W} height={H} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
            {beams}
          </svg>
          {scene.components.map((c) => {
            if (c.kind === 'beam') return null;
            const s = states[c.id];
            if (!s.visible) return null;
            const w = (c.w ?? DEFAULT_W[c.kind] ?? 0.5) * W;
            const pos = centre(c, W, H);
            const rx = (c.rx ?? DEFAULT_RX[c.kind] ?? 0) + s.rx;
            const rz = (c.rz ?? DEFAULT_RZ[c.kind] ?? 0) + s.rz;
            // A CSS filter, or opacity below 1, flattens everything under it
            // into one plane -- a 3D object would lose its depth (layers stop
            // separating, a laptop screen standing up turns edge-on). So 3D
            // objects get their glow from a plate behind them and appear without
            // a fade (their entrances move them in instead).
            const solid = THREE_D.has(c.kind);
            const filter = solid ? undefined
              : `brightness(${1 + s.bright})${s.glow > 0 ? ` drop-shadow(0 0 ${30 * s.glow}px ${accent})` : ''}`;
            return (
              <div key={c.id} style={{position: 'absolute', left: pos.x, top: pos.y, transformStyle: 'preserve-3d',
                transform: `translate(-50%,-50%) translate3d(${s.tx}px,${s.ty}px,${(c.z ?? 0) + s.tz}px) rotateX(${rx}deg) rotateY(${s.ry}deg) rotateZ(${rz}deg) scale(${Math.max(0.001, s.scale)})`,
                // 3D objects are shown or not: any partial opacity would flatten them.
                opacity: solid ? (s.opacity >= 0.2 ? undefined : 0) : s.opacity >= 0.999 ? undefined : s.opacity, filter}}>
                {solid && s.glow > 0 ? (
                  <div style={{position: 'absolute', left: '50%', top: '50%', width: w * 1.3, height: w * 1.3, transform: 'translate(-50%,-50%) translateZ(-30px)',
                    borderRadius: '50%', background: `radial-gradient(circle, ${accent}AA, transparent 65%)`, opacity: s.glow}} />
                ) : null}
                <Part c={c} s={s} w={w} accent={accent} theme={theme} frame={frame} />
                {s.shine >= 0 ? (
                  <div style={{position: 'absolute', inset: 0, overflow: 'hidden', pointerEvents: 'none', mixBlendMode: 'screen'}}>
                    <div style={{position: 'absolute', top: '-20%', bottom: '-20%', width: '30%', left: `${-40 + 140 * s.shine}%`,
                      background: 'linear-gradient(90deg, transparent, rgba(255,255,255,.65), transparent)', transform: 'skewX(-18deg)'}} />
                  </div>
                ) : null}
                {s.sparks.map((p, k) => (
                  <div key={k} style={{position: 'absolute', left: '50%', top: '50%', width: 60 + 220 * p, height: 60 + 220 * p,
                    transform: 'translate(-50%,-50%) translateZ(40px)', borderRadius: '50%', border: `4px solid ${accent}`, opacity: 1 - p,
                    boxShadow: `0 0 24px ${accent}`}} />
                ))}
              </div>
            );
          })}
        </AbsoluteFill>
      </AbsoluteFill>
      {results}
    </AbsoluteFill>
  );
};

export const Animate: React.FC<AnimateProps> = ({scenes, theme, accent}) => (
  <AbsoluteFill style={{background: '#000'}}>
    {scenes.map((scene, i) => (
      <Sequence key={i} from={scene.from - OVERLAP} durationInFrames={scene.duration + OVERLAP * 2} name={`${i + 1} ${scene.beat}`}>
        <Stage scene={scene} theme={theme} accent={accent} />
      </Sequence>
    ))}
  </AbsoluteFill>
);
