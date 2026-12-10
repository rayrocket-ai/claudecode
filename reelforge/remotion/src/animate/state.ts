import {backOut, bounceOut, clamp01, elasticOut, expoOut, power2Out, power3InOut} from '../ease';
import type {Action, Comp, State} from './types';

const ENTRANCES = new Set([
  'pop', 'rise', 'drop', 'slide-left', 'slide-right', 'flip', 'unfold', 'zoom-in', 'spin-in', 'assemble', 'type', 'draw',
]);

export const THREE_D = new Set(['photo', 'chip', 'laptop', 'phone', 'stack', 'nodes']);

const fresh = (): State => ({
  visible: true, opacity: 1, tx: 0, ty: 0, tz: 0, rx: 0, ry: 0, rz: 0, scale: 1, bright: 0, glow: 0,
  explode: 0, type: 1, draw: 1, count: 1, highlight: 0, light: 0, connect: 0, shine: -1, sparks: [],
});

// Fold every move on one component up to `frame` (scene frames) into its
// state. Entrances hide the component until they start; holds keep their end
// state; beats play and return. Pure function of the frame, like everything
// Remotion draws -- which is what makes a render repeatable.
export const stateAt = (comp: Comp, actions: Action[], frame: number, width: number): State => {
  const s = fresh();
  const mine = actions.filter((a) => a.target === comp.id);
  // A counter that only counts appears when it starts counting, not as a 0
  // sitting on screen waiting.
  const firstEntrance = mine.find((a) => ENTRANCES.has(a.move)) ?? mine.find((a) => a.move === 'count');
  if (firstEntrance) {
    if (frame < firstEntrance.from) return {...s, visible: false, opacity: 0};
  } else {
    // No entrance: settle in with the scene.
    const p = power2Out(frame / 8);
    s.opacity = p;
    s.scale = 0.94 + 0.06 * p;
  }
  // A component that is typed/drawn/counted starts empty, not full.
  if (mine.some((a) => a.move === 'type')) s.type = 0;
  if (mine.some((a) => a.move === 'draw')) s.draw = 0;
  if (mine.some((a) => a.move === 'count')) s.count = 0;
  // Apart before it assembles -- but only if assembling is the first thing it
  // does with its parts; a chip that explodes and then reassembles starts whole.
  const parts = mine.find((a) => a.move === 'assemble' || a.move === 'explode');
  if (parts && parts.move === 'assemble') s.explode = 1;
  // Boxed words and lit parts show from the start unless a move brings them in.
  s.highlight = mine.some((a) => a.move === 'highlight') ? 0 : 1;

  for (const a of mine) {
    if (frame < a.from) continue;
    const raw = clamp01((frame - a.from) / Math.max(1, a.duration));
    const live = raw < 1;
    const p = power3InOut(raw);
    switch (a.move) {
      case 'pop':
        s.scale *= Math.max(0.001, backOut(raw, 2.2));
        s.opacity *= clamp01(raw * 3);
        break;
      case 'rise':
        s.ty += (1 - expoOut(raw)) * 160;
        s.opacity *= clamp01(raw * 2);
        break;
      case 'drop':
        s.ty -= (1 - bounceOut(raw)) * 320;
        s.opacity *= clamp01(raw * 4);
        break;
      case 'slide-left':
        s.tx += (1 - expoOut(raw)) * width * 0.8;
        break;
      case 'slide-right':
        s.tx -= (1 - expoOut(raw)) * width * 0.8;
        break;
      case 'flip':
        s.ry += (1 - backOut(raw)) * -100;
        s.opacity *= clamp01(raw * 3);
        break;
      case 'unfold':
        s.rx += (1 - backOut(raw)) * -95;
        s.opacity *= clamp01(raw * 3);
        break;
      case 'zoom-in':
        s.scale *= 1 + (1 - expoOut(raw)) * 1.6;
        s.opacity *= clamp01(raw * 2.5);
        break;
      case 'spin-in':
        s.rz += (1 - backOut(raw)) * -210;
        s.scale *= 0.25 + 0.75 * power2Out(raw);
        s.opacity *= clamp01(raw * 3);
        break;
      case 'assemble':
        s.explode = Math.min(s.explode, 1 - p);
        s.opacity *= clamp01(raw * 3);
        break;
      case 'type':
        s.type = raw;
        break;
      case 'draw':
        s.draw = p;
        break;
      case 'explode':
        s.explode = Math.max(s.explode, p);
        break;
      case 'orbit':
        s.ry += 360 * p;
        break;
      case 'tilt':
        s.rx += 20 * p;
        break;
      case 'lift':
        s.tz += 150 * backOut(raw);
        break;
      case 'glow':
        s.glow = Math.max(s.glow, live ? Math.sin(raw * Math.PI) * 0.6 + raw * 0.4 : 0.4);
        break;
      case 'count':
        s.count = power2Out(raw);
        break;
      case 'highlight':
        s.highlight = power2Out(raw);
        break;
      case 'light-up':
        s.light = raw;
        break;
      case 'connect':
        s.connect = raw;
        break;
      case 'dim':
        s.opacity *= 1 - 0.6 * p;
        break;
      case 'exit':
        s.scale *= 1 - p;
        s.opacity *= 1 - p;
        if (!live) s.visible = false;
        break;
      case 'pulse':
        if (live) s.scale *= 1 + 0.14 * Math.sin(raw * Math.PI);
        break;
      case 'shake':
        if (live) s.tx += Math.sin(raw * Math.PI * 8) * 16 * (1 - raw);
        break;
      case 'wobble':
        if (live) s.rz += Math.sin(raw * Math.PI * 6) * 9 * (1 - raw);
        break;
      case 'bounce':
        if (live) s.ty -= Math.sin(raw * Math.PI) * 70;
        break;
      case 'shine':
        if (live) s.shine = raw;
        break;
      case 'tick':
        if (live) {
          s.scale *= 1 + 0.045 * Math.sin(raw * Math.PI);
          s.bright += 0.22 * Math.sin(raw * Math.PI);
        }
        break;
      case 'spark':
        if (live) s.sparks.push(raw);
        break;
      default:
        break;
    }
  }
  // Elastic settle on the scale so entrances land with a little life.
  if (s.scale > 0 && firstEntrance && frame - firstEntrance.from < firstEntrance.duration * 2) {
    const r = clamp01((frame - firstEntrance.from) / (firstEntrance.duration * 2));
    s.scale *= 0.985 + 0.015 * elasticOut(r);
  }
  return s;
};
