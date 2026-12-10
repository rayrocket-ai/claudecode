import React from 'react';
import {Img, random, staticFile} from 'remotion';
import {clamp01} from '../ease';
import type {Comp, State} from './types';

// The components an explainer is built from. Each is drawn at its own size
// in its own plane; the stage (Animate.tsx) places, turns and moves it.
// 3D objects are CSS boxes -- six faces in preserve-3d -- so a photo of a real
// part becomes the face of a slab with thickness that can tilt, lift and
// come apart in layers, which is the reference's "model it from a real
// photo" done without a modelling step.

export const SANS = '"Inter Display", Inter, "DejaVu Sans", sans-serif';
export const MONO = '"JetBrains Mono", "DejaVu Sans Mono", monospace';
const PALETTE = ['#FFB020', '#34C759', '#D946EF', '#FF2D8B', '#3B82F6', '#14B8A6', '#F97316', '#A78BFA'];

export const DEFAULT_W: Record<string, number> = {
  headline: 0.9, terminal: 0.86, pill: 0.42, icon: 0.16, counter: 0.62, chart: 0.7, beam: 0, image: 0.6,
  photo: 0.62, chip: 0.6, laptop: 0.66, phone: 0.34, stack: 0.56, nodes: 0.84,
};
export const DEFAULT_RX: Record<string, number> = {photo: 50, chip: 54, stack: 56, laptop: 56, phone: 22};
export const DEFAULT_RZ: Record<string, number> = {photo: -26, chip: -30, stack: -28, phone: -10};

type Faces = {w: number; h: number; d: number; face?: React.CSSProperties; side: string; children?: React.ReactNode};

// A box of w x h x d px, front face toward the viewer.
export const Box: React.FC<Faces> = ({w, h, d, face, side, children}) => {
  const plate: React.CSSProperties = {position: 'absolute', backfaceVisibility: 'hidden'};
  return (
    <div style={{position: 'relative', width: w, height: h, transformStyle: 'preserve-3d'}}>
      <div style={{...plate, left: 0, top: 0, width: w, height: h, transform: `rotateY(180deg) translateZ(${d / 2}px)`, background: side}} />
      <div style={{...plate, left: (w - d) / 2, top: 0, width: d, height: h, transform: `rotateY(-90deg) translateZ(${w / 2}px)`, background: side, filter: 'brightness(.75)'}} />
      <div style={{...plate, left: (w - d) / 2, top: 0, width: d, height: h, transform: `rotateY(90deg) translateZ(${w / 2}px)`, background: side, filter: 'brightness(.6)'}} />
      <div style={{...plate, left: 0, top: (h - d) / 2, width: w, height: d, transform: `rotateX(90deg) translateZ(${h / 2}px)`, background: side, filter: 'brightness(.9)'}} />
      <div style={{...plate, left: 0, top: (h - d) / 2, width: w, height: d, transform: `rotateX(-90deg) translateZ(${h / 2}px)`, background: side, filter: 'brightness(.5)'}} />
      <div style={{...plate, left: 0, top: 0, width: w, height: h, transform: `translateZ(${d / 2}px)`, overflow: 'hidden', ...face}}>
        {children}
      </div>
    </div>
  );
};

const Layer: React.FC<{z: number; children: React.ReactNode; style?: React.CSSProperties}> = ({z, children, style}) => (
  <div style={{position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', transform: `translateZ(${z}px)`, transformStyle: 'preserve-3d', ...style}}>
    {children}
  </div>
);

// --- flat pieces ------------------------------------------------------------

const Headline: React.FC<{c: Comp; s: State; w: number; accent: string; dark: boolean}> = ({c, s, w, dark}) => {
  const tokens = (c.text || '').split(/\s+/).filter(Boolean);
  const shown = s.type >= 1 ? tokens.length : Math.ceil(s.type * tokens.length);
  const size = w * 0.115;
  return (
    <div style={{width: w, textAlign: 'center', fontFamily: SANS, fontWeight: 900, fontSize: size, lineHeight: 1.08, letterSpacing: '-0.03em', textTransform: 'uppercase'}}>
      {tokens.map((t, i) => {
        const boxed = /^\[.*\]$/.test(t);
        const word = boxed ? t.slice(1, -1) : t;
        return (
          <span key={i} style={{display: 'inline-block', position: 'relative', margin: `0 ${size * 0.12}px`, opacity: i < shown ? 1 : 0,
            transform: `translateY(${i < shown ? 0 : size * 0.3}px)`, color: dark ? '#111' : '#fff',
            textShadow: dark ? 'none' : '0 4px 0 #2a1650, 0 10px 30px rgba(0,0,0,.5)'}}>
            {boxed ? (
              <span style={{position: 'absolute', inset: `${-size * 0.04}px ${-size * 0.1}px`, background: '#7C3AED', border: '4px solid #C4B5FD',
                transform: `scaleX(${s.highlight})`, transformOrigin: '0 50%', zIndex: -1}}>
                {[0, 1, 2, 3].map((k) => (
                  <span key={k} style={{position: 'absolute', width: 14, height: 14, background: '#fff', border: '2px solid #7C3AED',
                    left: k % 2 ? undefined : -9, right: k % 2 ? -9 : undefined, top: k < 2 ? -9 : undefined, bottom: k < 2 ? undefined : -9}} />
                ))}
              </span>
            ) : null}
            {word}
          </span>
        );
      })}
    </div>
  );
};

const Terminal: React.FC<{c: Comp; s: State; w: number; frame: number}> = ({c, s, w, frame}) => {
  const text = c.text || '';
  const n = Math.round(clamp01(s.type) * text.length);
  const typed = text.slice(0, n);
  const hl = c.highlight || '';
  const at = hl ? typed.indexOf(hl) : -1;
  const size = w * 0.07;
  const cursor = Math.floor(frame / 8) % 2 === 0 || s.type < 1;
  return (
    <div style={{width: w, padding: size * 0.6, background: 'rgba(8,8,14,.72)', borderRadius: 18, border: '1px solid rgba(255,255,255,.12)',
      fontFamily: SANS, fontWeight: 600, fontSize: size, lineHeight: 1.3, color: '#F5F5F7', boxShadow: '0 20px 60px rgba(0,0,0,.45)'}}>
      <span style={{color: '#34D399', fontFamily: MONO, marginRight: size * 0.35}}>{'>'}</span>
      {at >= 0 ? (
        <>
          {typed.slice(0, at)}
          <span style={{background: `rgba(124,58,237,${0.25 + 0.75 * s.highlight})`, padding: '0 6px', borderRadius: 4}}>{typed.slice(at, at + hl.length)}</span>
          {typed.slice(at + hl.length)}
        </>
      ) : (
        typed
      )}
      {cursor ? <span style={{display: 'inline-block', width: size * 0.5, height: size * 0.95, background: '#F5F5F7', marginLeft: 4, verticalAlign: '-0.12em'}} /> : null}
    </div>
  );
};

const Pill: React.FC<{text: string; w: number; accent: string; dark?: boolean}> = ({text, w, accent, dark}) => (
  <div style={{display: 'inline-flex', alignItems: 'center', gap: 14, padding: '14px 26px', borderRadius: 999, maxWidth: w * 1.6,
    background: dark ? '#fff' : 'rgba(20,18,40,.85)', border: `2px solid ${accent}`, color: dark ? '#111' : '#fff',
    fontFamily: MONO, fontWeight: 700, fontSize: 30, whiteSpace: 'nowrap', boxShadow: '0 10px 30px rgba(0,0,0,.35)'}}>
    <span style={{width: 14, height: 14, borderRadius: 7, background: accent}} />
    {text}
  </div>
);

const fmt = (v: number): string => Math.round(v).toLocaleString('en-US');

const Counter: React.FC<{c: Comp; s: State; w: number; accent: string; dark: boolean}> = ({c, s, w, accent, dark}) => (
  <div style={{width: w, textAlign: 'center', fontFamily: SANS, fontWeight: 900, fontSize: w * 0.17, letterSpacing: '-0.03em',
    color: dark ? '#111' : '#fff', textShadow: `0 0 ${30 + 40 * s.glow}px ${accent}88`}}>
    {c.prefix || ''}
    {fmt((c.value ?? 100) * s.count)}
    {c.suffix || ''}
    {c.label ? <div style={{fontSize: w * 0.05, fontWeight: 600, fontFamily: MONO, opacity: 0.75, letterSpacing: 0}}>{c.label}</div> : null}
  </div>
);

export const chartPath = (seed: string, w: number, h: number, n = 14): string => {
  const pts: string[] = [];
  for (let i = 0; i < n; i++) {
    const x = (i / (n - 1)) * w;
    const trend = 1 - Math.pow(i / (n - 1), 1.6);
    const y = h * (0.12 + 0.76 * trend) + (random(`${seed}${i}`) - 0.5) * h * 0.16;
    pts.push(`${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`);
  }
  return pts.join(' ');
};

const Chart: React.FC<{c: Comp; s: State; w: number; accent: string}> = ({c, s, w, accent}) => {
  const h = w * 0.6;
  const path = chartPath(c.id, w, h);
  const len = w * 2.2;
  return (
    <svg width={w} height={h} style={{overflow: 'visible'}}>
      <path d={`M0,0 L0,${h} L${w},${h}`} stroke="rgba(255,255,255,.5)" strokeWidth={3} fill="none" />
      <path d={path} stroke={accent} strokeWidth={9} fill="none" strokeLinecap="round" strokeLinejoin="round"
        strokeDasharray={len} strokeDashoffset={len * (1 - s.draw)} style={{filter: `drop-shadow(0 0 ${10 + 20 * s.glow}px ${accent})`}} />
      {c.label ? <text x={8} y={-14} fill="#fff" fontFamily={MONO} fontSize={30}>{c.label}</text> : null}
    </svg>
  );
};

// --- 3D objects --------------------------------------------------------------

const Photo: React.FC<{c: Comp; s: State; w: number}> = ({c, s, w}) => {
  const h = w * 0.68;
  const layers = c.layers || [];
  const img = (src: string) => <Img src={staticFile(src)} style={{width: '100%', height: '100%', objectFit: 'cover'}} />;
  return (
    <div style={{position: 'relative', width: w, height: h, transformStyle: 'preserve-3d'}}>
      <Box w={w} h={h} d={26} side="#2a2a30" face={{borderRadius: 4}}>
        {c.src ? img(c.src) : null}
      </Box>
      {layers.length
        ? layers.map((src, i) => (
            <Layer key={i} z={20 + (i + 1) * (14 + 150 * s.explode)}>
              <Box w={w * (0.92 - i * 0.06)} h={h * (0.92 - i * 0.06)} d={14} side="#3a3a44">{img(src)}</Box>
            </Layer>
          ))
        : s.explode > 0.01 ? (
            <Layer z={20 + 160 * s.explode} style={{opacity: 0.85}}>
              <Box w={w * 0.9} h={h * 0.9} d={10} side="rgba(180,200,255,.35)" face={{background: 'rgba(170,190,255,.18)', border: '3px solid rgba(200,215,255,.8)'}} />
            </Layer>
          ) : null}
    </div>
  );
};

const Chip: React.FC<{c: Comp; s: State; w: number; accent: string}> = ({c, s, w, accent}) => {
  const n = Math.max(4, Math.min(64, c.cores ?? 36));
  const cols = Math.ceil(Math.sqrt(n));
  const lit = Math.floor(clamp01(s.light) * n + 1e-6);
  const board = {
    background: '#0F5132',
    backgroundImage:
      'repeating-linear-gradient(90deg, rgba(212,175,55,.35) 0 2px, transparent 2px 38px), repeating-linear-gradient(0deg, rgba(212,175,55,.25) 0 2px, transparent 2px 46px)',
  };
  const pkg = w * 0.56;
  const die = pkg * 0.72;
  return (
    <div style={{position: 'relative', width: w, height: w * 0.8, transformStyle: 'preserve-3d'}}>
      <Box w={w} h={w * 0.8} d={14} side="#0A3A24" face={board} />
      <Layer z={20 + 110 * s.explode}>
        <Box w={pkg} h={pkg} d={22} side="#2B2D33" face={{background: 'linear-gradient(135deg,#4A4D55,#2A2C31)', border: '3px solid #6B6F78'}}>
          {Array.from({length: 24}, (_, i) => (
            <span key={i} style={{position: 'absolute', width: 10, height: 10, background: '#D4AF37',
              left: i < 12 ? 6 + (i % 12) * (pkg - 22) / 11 : i % 2 ? 4 : pkg - 14,
              top: i < 6 ? 4 : i < 12 ? pkg - 14 : 10 + ((i - 12) / 2) * (pkg / 7)}} />
          ))}
        </Box>
      </Layer>
      <Layer z={46 + 230 * s.explode}>
        <Box w={die} h={die} d={10} side="#111" face={{background: '#0C0C10', display: 'grid', gridTemplateColumns: `repeat(${cols}, 1fr)`, gap: 4, padding: 8}}>
          {Array.from({length: n}, (_, i) => (
            <span key={i} style={{background: i < lit ? accent : '#22252C', borderRadius: 2,
              boxShadow: i < lit ? `0 0 12px ${accent}` : 'none'}} />
          ))}
        </Box>
      </Layer>
      {c.label ? (
        <Layer z={70 + 240 * s.explode}>
          <div style={{fontFamily: MONO, fontWeight: 800, fontSize: w * 0.06, color: '#fff', textShadow: '0 2px 10px #000', transform: `translateY(${w * 0.42}px)`}}>{c.label}</div>
        </Layer>
      ) : null}
    </div>
  );
};

const Screen: React.FC<{c: Comp; s: State; w: number; h: number; accent: string}> = ({c, s, w, h, accent}) => {
  const what = c.screen || 'chart';
  if (what === 'chart') {
    const path = chartPath(`${c.id}-screen`, w * 0.86, h * 0.5);
    const len = w * 2.4;
    return (
      <div style={{position: 'absolute', inset: 0, background: '#0E0F1A', padding: w * 0.06, fontFamily: SANS, color: '#fff'}}>
        <div style={{fontSize: w * 0.075, fontWeight: 800}}>{c.text || ''}</div>
        <svg width={w * 0.86} height={h * 0.5} style={{marginTop: h * 0.06, overflow: 'visible'}}>
          <path d={path} stroke={accent} strokeWidth={5} fill="none" strokeDasharray={len} strokeDashoffset={len * (1 - clamp01(s.light))} />
        </svg>
        <div style={{display: 'flex', gap: 8, marginTop: 6}}>
          {PALETTE.slice(0, 5).map((col, i) => <span key={i} style={{width: w * 0.04, height: w * 0.04, borderRadius: 4, background: col, opacity: s.light * 5 > i ? 1 : 0.25}} />)}
        </div>
      </div>
    );
  }
  return (
    <div style={{position: 'absolute', inset: 0, background: '#0E0F1A', padding: w * 0.07, fontFamily: SANS, color: '#fff', fontSize: w * 0.075, fontWeight: 800}}>
      {what}
      {Array.from({length: 4}, (_, i) => (
        <div key={i} style={{height: h * 0.08, marginTop: h * 0.06, borderRadius: 6, width: `${90 - i * 14}%`,
          background: s.light * 4 > i ? accent : 'rgba(255,255,255,.12)'}} />
      ))}
    </div>
  );
};

const Laptop: React.FC<{c: Comp; s: State; w: number; accent: string}> = ({c, s, w, accent}) => {
  const bh = w * 0.62;
  const sh = w * 0.62;
  const keys = {background: 'linear-gradient(180deg,#D9DCE3,#B9BDC8)', backgroundImage:
    'linear-gradient(180deg,#D9DCE3,#B9BDC8), repeating-linear-gradient(90deg, transparent 0 4px, rgba(0,0,0,.0) 4px)'};
  return (
    <div style={{position: 'relative', width: w, height: bh, transformStyle: 'preserve-3d'}}>
      <Box w={w} h={bh} d={16} side="#A7ABB5" face={keys}>
        <div style={{position: 'absolute', left: '8%', right: '8%', top: '10%', height: '52%', display: 'grid', gridTemplateColumns: 'repeat(12,1fr)', gap: 5}}>
          {Array.from({length: 48}, (_, i) => <span key={i} style={{background: i % 7 === 3 ? '#8B7CF6' : '#6B6F7A', borderRadius: 3}} />)}
        </div>
        <div style={{position: 'absolute', left: '34%', right: '34%', bottom: '8%', height: '22%', borderRadius: 8, background: 'rgba(0,0,0,.12)'}} />
      </Box>
      <div style={{position: 'absolute', left: 0, top: -sh, width: w, height: sh, transformStyle: 'preserve-3d', transformOrigin: '50% 100%',
        transform: `translateZ(8px) rotateX(${-96 + 10 * s.explode}deg) translateZ(${s.explode * 60}px)`}}>
        <Box w={w} h={sh} d={10} side="#9DA1AB" face={{background: '#1A1B22', padding: 10}}>
          <div style={{position: 'absolute', inset: 10, overflow: 'hidden', borderRadius: 6}}>
            <Screen c={c} s={s} w={w - 20} h={sh - 20} accent={accent} />
          </div>
        </Box>
      </div>
    </div>
  );
};

const Phone: React.FC<{c: Comp; s: State; w: number; accent: string}> = ({c, s, w, accent}) => {
  const h = w * 2.05;
  return (
    <Box w={w} h={h} d={18} side="#2C2C30" face={{background: '#0A0A0C', borderRadius: w * 0.12, border: '6px solid #3A3A40'}}>
      <div style={{position: 'absolute', inset: 10, borderRadius: w * 0.1, overflow: 'hidden'}}>
        <Screen c={c} s={s} w={w - 20} h={h - 20} accent={accent} />
      </div>
    </Box>
  );
};

const Stack: React.FC<{c: Comp; s: State; w: number; accent: string}> = ({c, s, w, accent}) => {
  const layers = c.layers && c.layers.length ? c.layers : ['', '', ''];
  const h = w * 0.62;
  const lit = clamp01(s.light) * layers.length;
  return (
    <div style={{position: 'relative', width: w, height: h, transformStyle: 'preserve-3d'}}>
      {layers.map((label, i) => (
        <Layer key={i} z={i * (34 + 130 * s.explode)}>
          <Box w={w} h={h} d={22} side={i < lit ? accent : '#3B3F4E'}
            face={{background: i < lit ? `${accent}DD` : 'rgba(40,44,60,.92)', border: '3px solid rgba(255,255,255,.25)', display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
            <span style={{fontFamily: MONO, fontWeight: 800, fontSize: w * 0.075, color: '#fff'}}>{label}</span>
          </Box>
        </Layer>
      ))}
    </div>
  );
};

export const nodeGeometry = (c: Comp, w: number) => {
  const items = c.items && c.items.length ? c.items : ['A', 'B', 'C', 'D', 'E', 'F'];
  const cols = Math.min(3, items.length);
  const rows = Math.ceil(items.length / cols);
  const cw = (w - (cols - 1) * 24) / cols;
  const ch = cw * 0.78;
  const h = rows * ch + (rows - 1) * 24;
  const centres = items.map((_, i) => ({
    x: (i % cols) * (cw + 24) + cw / 2 - w / 2,
    y: Math.floor(i / cols) * (ch + 24) + ch / 2 - h / 2,
  }));
  return {items, cols, cw, ch, h, centres};
};

const Nodes: React.FC<{c: Comp; s: State; w: number; accent: string}> = ({c, s, w}) => {
  const g = nodeGeometry(c, w);
  const lit = clamp01(s.light) * g.items.length;
  return (
    <div style={{position: 'relative', width: w, height: g.h, transformStyle: 'preserve-3d'}}>
      {g.items.map((label, i) => {
        const col = PALETTE[i % PALETTE.length];
        const on = s.light === 0 || i < lit;
        return (
          <div key={i} style={{position: 'absolute', left: g.centres[i].x + w / 2 - g.cw / 2, top: g.centres[i].y + g.h / 2 - g.ch / 2,
            transformStyle: 'preserve-3d', transform: `translateZ(${on ? 24 : 0}px)`}}>
            <Box w={g.cw} h={g.ch} d={12} side="#3A3D48"
              face={{background: 'linear-gradient(160deg,#585C69,#3A3D48)', border: `3px solid ${on ? '#fff' : 'rgba(255,255,255,.2)'}`, borderRadius: 8,
                display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 8, opacity: on ? 1 : 0.55}}>
              <span style={{width: g.cw * 0.34, height: g.cw * 0.34, borderRadius: '50%', background: col, color: '#fff', display: 'flex',
                alignItems: 'center', justifyContent: 'center', fontFamily: SANS, fontWeight: 900, fontSize: g.cw * 0.18,
                boxShadow: on ? `0 0 24px ${col}` : 'none'}}>
                {(label || '?').trim().charAt(0).toUpperCase()}
              </span>
              <span style={{fontFamily: MONO, fontSize: g.cw * 0.09, color: '#E5E7EB', fontWeight: 700}}>{label}</span>
            </Box>
          </div>
        );
      })}
    </div>
  );
};

// --- dispatch -----------------------------------------------------------------

export const Part: React.FC<{c: Comp; s: State; w: number; accent: string; theme: string; frame: number}> = ({c, s, w, accent, theme, frame}) => {
  const dark = theme === 'paper';
  switch (c.kind) {
    case 'headline':
      return <Headline c={c} s={s} w={w} accent={accent} dark={dark} />;
    case 'terminal':
      return <Terminal c={c} s={s} w={w} frame={frame} />;
    case 'pill':
      return <Pill text={c.text || c.label || ''} w={w} accent={accent} dark={dark} />;
    case 'icon':
      return (
        <div style={{width: w, height: w, borderRadius: '50%', background: 'rgba(255,255,255,.1)', border: `3px solid ${accent}`, display: 'flex',
          alignItems: 'center', justifyContent: 'center', fontSize: w * 0.55, boxShadow: `0 0 ${20 + 40 * s.glow}px ${accent}`}}>
          {c.text || '★'}
        </div>
      );
    case 'counter':
      return <Counter c={c} s={s} w={w} accent={accent} dark={dark} />;
    case 'chart':
      return <Chart c={c} s={s} w={w} accent={accent} />;
    case 'image':
      return (
        <div style={{width: w, height: w * 0.62, borderRadius: 16, overflow: 'hidden', boxShadow: '0 20px 60px rgba(0,0,0,.5)'}}>
          {c.src ? <Img src={staticFile(c.src)} style={{width: '100%', height: '100%', objectFit: 'cover'}} /> : null}
        </div>
      );
    case 'photo':
      return <Photo c={c} s={s} w={w} />;
    case 'chip':
      return <Chip c={c} s={s} w={w} accent={accent} />;
    case 'laptop':
      return <Laptop c={c} s={s} w={w} accent={accent} />;
    case 'phone':
      return <Phone c={c} s={s} w={w} accent={accent} />;
    case 'stack':
      return <Stack c={c} s={s} w={w} accent={accent} />;
    case 'nodes':
      return <Nodes c={c} s={s} w={w} accent={accent} />;
    default:
      return null;
  }
};
