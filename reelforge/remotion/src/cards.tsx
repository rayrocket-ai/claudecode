import React from 'react';
import {AbsoluteFill, Img, interpolate, OffthreadVideo, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {CLAMP} from './ease';
import type {Anchor} from './types';

// The talking-head-with-cards set, studied from reference 4
// (docs/REFERENCE-FORMATS.md): a hook title in white boxes with the payoff
// words in red, a section header that sticks to the top while a point is
// made, a floating card that shows the thing being talked about, a logo tag
// when a tool is named, and a stack of call-to-action boxes. Flat boxes and
// plain sans type -- the look is "notes stuck on the video", not broadcast
// graphics.

const SANS = 'Inter, "DejaVu Sans", "Noto Sans", system-ui, sans-serif';

const useExit = (duration: number, frames = 8): number => {
  const frame = useCurrentFrame();
  return interpolate(frame, [duration - frames, duration], [1, 0], CLAMP);
};

// `*word*` marks the words drawn in the accent colour.
const accented = (text: string, accent: string): React.ReactNode[] =>
  text.split(/(\*[^*]+\*)/g).filter(Boolean).map((part, i) =>
    part.startsWith('*') && part.endsWith('*') ? (
      <span key={i} style={{color: accent}}>
        {part.slice(1, -1)}
      </span>
    ) : (
      <React.Fragment key={i}>{part}</React.Fragment>
    ),
  );

// One line of text on its own box. Each line is its own box, as in the
// reference -- a ragged right edge, not a paragraph in a rectangle.
const BoxLine: React.FC<{
  children: React.ReactNode;
  bg: string;
  fg: string;
  size: number;
  reveal: number; // 0..1, wipes the box open left to right
  weight?: number;
  font?: string;
  italic?: boolean;
}> = ({children, bg, fg, size, reveal, weight = 500, font = SANS, italic = false}) => (
  <div style={{display: 'block', lineHeight: 0}}>
    <span
      style={{
        display: 'inline-block',
        background: bg,
        color: fg,
        fontFamily: font,
        fontWeight: weight,
        fontStyle: italic ? 'italic' : 'normal',
        fontSize: size,
        lineHeight: 1.18,
        padding: `${size * 0.06}px ${size * 0.26}px ${size * 0.1}px`,
        letterSpacing: '-0.01em',
        clipPath: `inset(0 ${(1 - reveal) * 100}% 0 0)`,
        whiteSpace: 'pre',
      }}
    >
      {children}
    </span>
  </div>
);

export const Title: React.FC<{duration: number; text?: string; accent?: string; y?: number; size?: number}> = ({
  duration,
  text = '',
  accent = '#E8212B',
  y = 0.74,
  size = 0.031,
}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const exit = useExit(duration);
  const lines = text.split('\n');
  return (
    <AbsoluteFill style={{opacity: exit}}>
      <div style={{position: 'absolute', left: width * 0.07, top: y * height, transform: 'translateY(-50%)'}}>
        {lines.map((line, i) => (
          <BoxLine
            key={i}
            bg="#FFFFFF"
            fg="#0D0D0D"
            size={height * size}
            reveal={spring({frame: frame - i * 3, fps, config: {damping: 20, mass: 0.6}})}
          >
            {accented(line, accent)}
          </BoxLine>
        ))}
      </div>
    </AbsoluteFill>
  );
};

export const Header: React.FC<{
  duration: number;
  text?: string;
  highlight?: string;
  highlightColor?: string;
  top?: number;
  size?: number;
}> = ({duration, text = '', highlight = '', highlightColor = '#FFD400', top = 0.1, size = 0.026}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const exit = useExit(duration);
  const lines = text ? text.split('\n') : [];
  const px = height * size;
  return (
    <AbsoluteFill style={{opacity: exit}}>
      <div style={{position: 'absolute', left: width * 0.06, top: top * height}}>
        {lines.map((line, i) => (
          <BoxLine key={i} bg="#FFFFFF" fg="#0D0D0D" size={px}
            reveal={spring({frame: frame - i * 3, fps, config: {damping: 20, mass: 0.6}})}>
            {line}
          </BoxLine>
        ))}
        {highlight ? (
          <div style={{marginTop: px * 0.5}}>
            <BoxLine bg={highlightColor} fg="#0D0D0D" size={px}
              reveal={spring({frame: frame - lines.length * 3 - 4, fps, config: {damping: 18, mass: 0.6}})}>
              {highlight}
            </BoxLine>
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};

const corner = (anchor: Anchor, w: number, h: number, W: number, H: number): {left: number; top: number} => {
  const mx = W * 0.05;
  const top = H * 0.06;
  switch (anchor) {
    case 'tl':
      return {left: mx, top};
    case 'bl':
      return {left: mx, top: H * 0.62 - h};
    case 'br':
      return {left: W - mx - w, top: H * 0.62 - h};
    case 'c':
      return {left: (W - w) / 2, top: (H - h) / 2.6};
    default:
      return {left: W - mx - w, top};
  }
};

// A floating card: the clip or still being talked about, pinned beside the
// speaker's head. It lands with a little overshoot and then bobs, so it reads
// as a thing held up to the camera rather than a hole cut in the picture.
export const Card: React.FC<{
  duration: number;
  src?: string;
  isVideo?: boolean;
  anchor?: Anchor;
  width?: number; // fraction of the frame's width
  aspect?: number; // height / width; default portrait 16:9
  radius?: number;
}> = ({duration, src = '', isVideo = false, anchor = 'tr', width = 0.42, aspect = 16 / 9, radius = 10}) => {
  const frame = useCurrentFrame();
  const {fps, width: W, height: H} = useVideoConfig();
  const w = W * width;
  const h = Math.min(w * aspect, H * 0.5);
  const pos = corner(anchor, w, h, W, H);
  const enter = spring({frame, fps, config: {damping: 12, mass: 0.7}});
  const exitT = interpolate(frame, [duration - 9, duration], [0, 1], CLAMP);
  const side = anchor === 'tl' || anchor === 'bl' ? -1 : 1;
  const bob = Math.sin((frame / fps) * 1.6) * H * 0.003;
  const scale = (0.7 + 0.3 * enter) * (1 - 0.25 * exitT);
  if (!src) return null;
  return (
    <AbsoluteFill>
      <div
        style={{
          position: 'absolute',
          left: pos.left,
          top: pos.top + bob,
          width: w,
          height: h,
          borderRadius: radius,
          overflow: 'hidden',
          background: '#111',
          boxShadow: '0 18px 50px rgba(0,0,0,.45)',
          opacity: Math.min(1, enter * 1.4) * (1 - exitT),
          transform: `translateX(${(1 - enter) * side * W * 0.12}px) scale(${scale}) rotate(${(1 - enter) * side * 4}deg)`,
          transformOrigin: side > 0 ? '100% 0%' : '0% 0%',
        }}
      >
        {isVideo ? (
          <OffthreadVideo src={staticFile(src)} muted style={{width: '100%', height: '100%', objectFit: 'cover'}} />
        ) : (
          <Img src={staticFile(src)} style={{width: '100%', height: '100%', objectFit: 'cover'}} />
        )}
      </div>
    </AbsoluteFill>
  );
};

// A tool or brand named out loud: black plate, heavy italic name, slammed in.
export const Tag: React.FC<{duration: number; text?: string; anchor?: Anchor; color?: string; bg?: string; top?: number}> = ({
  duration,
  text = '',
  anchor = 'tl',
  color = '#F4F1DE',
  bg = '#0B0B0B',
  top,
}) => {
  const frame = useCurrentFrame();
  const {fps, width: W, height: H} = useVideoConfig();
  const slam = spring({frame, fps, config: {damping: 10, mass: 0.5, stiffness: 180}});
  const exit = useExit(duration, 6);
  const px = H * 0.04;
  const right = anchor === 'tr' || anchor === 'br';
  return (
    <AbsoluteFill>
      <div
        style={{
          position: 'absolute',
          [right ? 'right' : 'left']: W * 0.07,
          top: top !== undefined ? H * top : anchor === 'bl' || anchor === 'br' ? H * 0.6 : H * 0.21,
          background: bg,
          color,
          fontFamily: '"Inter Display", Inter, sans-serif',
          fontWeight: 900,
          fontStyle: 'italic',
          fontSize: px,
          padding: `${px * 0.32}px ${px * 0.6}px`,
          letterSpacing: '-0.02em',
          transform: `scale(${1.6 - 0.6 * slam})`,
          opacity: Math.min(1, slam * 2) * exit,
        }}
      >
        {text}
      </div>
    </AbsoluteFill>
  );
};

type CtaLine = {text: string; bg?: string; fg?: string};

// Call-to-action boxes stacked top-left, each popping in after the last:
// "skill folder in / AI FOR SAVAGES" then "LINK IN BIO".
export const Cta: React.FC<{duration: number; lines?: CtaLine[]; top?: number}> = ({duration, lines = [], top = 0.1}) => {
  const frame = useCurrentFrame();
  const {fps, width: W, height: H} = useVideoConfig();
  const exit = useExit(duration);
  const px = H * 0.028;
  const palette: CtaLine[] = [
    {text: '', bg: '#FFD400', fg: '#0D0D0D'},
    {text: '', bg: '#0D0D0D', fg: '#39FF5A'},
  ];
  return (
    <AbsoluteFill style={{opacity: exit}}>
      <div style={{position: 'absolute', left: W * 0.06, top: top * H}}>
        {lines.map((line, i) => {
          const pop = spring({frame: frame - i * 8, fps, config: {damping: 11, mass: 0.6}});
          const base = palette[i % palette.length];
          return (
            <div key={i} style={{marginBottom: px * 0.45, transform: `scale(${pop})`, transformOrigin: '0 50%'}}>
              {line.text.split('\n').map((t, j) => (
                <BoxLine key={j} bg={line.bg ?? base.bg!} fg={line.fg ?? base.fg!} size={px} reveal={1} weight={600}
                  italic={i > 0}>
                  {t}
                </BoxLine>
              ))}
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
