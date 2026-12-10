import type {Ease} from './types';

export const clamp01 = (p: number): number => Math.min(1, Math.max(0, p));

// Identical curves to filters.ease_expr in the ffmpeg engine, so a push-in
// moves the same way whichever engine draws it.
export const ease = (kind: Ease, p: number): number => {
  const t = clamp01(p);
  if (kind === 'linear') return t;
  if (kind === 'inOutCubic') return t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2;
  return 1 - (1 - t) ** 3; // outCubic: fast start, gentle settle
};

export const CLAMP = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

// The GSAP vocabulary, for the animated explainers (reference 4 names GSAP
// as the engine). Same curves, evaluated per frame, so they render exactly.
export const power2Out = (p: number): number => 1 - (1 - clamp01(p)) ** 2;
export const power3InOut = (p: number): number => {
  const t = clamp01(p);
  return t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2;
};
export const expoOut = (p: number): number => {
  const t = clamp01(p);
  return t >= 1 ? 1 : 1 - 2 ** (-10 * t);
};
export const backOut = (p: number, s = 1.7): number => {
  const t = clamp01(p) - 1;
  return 1 + (s + 1) * t ** 3 + s * t ** 2;
};
export const elasticOut = (p: number): number => {
  const t = clamp01(p);
  if (t === 0 || t === 1) return t;
  return 2 ** (-10 * t) * Math.sin(((t * 10 - 0.75) * 2 * Math.PI) / 3) + 1;
};
export const bounceOut = (p: number): number => {
  let t = clamp01(p);
  const n = 7.5625;
  const d = 2.75;
  if (t < 1 / d) return n * t * t;
  if (t < 2 / d) return n * (t -= 1.5 / d) * t + 0.75;
  if (t < 2.5 / d) return n * (t -= 2.25 / d) * t + 0.9375;
  return n * (t -= 2.625 / d) * t + 0.984375;
};
