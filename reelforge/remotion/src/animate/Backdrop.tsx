import React from 'react';
import {AbsoluteFill, random, useCurrentFrame, useVideoConfig} from 'remotion';

// Three backdrops. "space" is the reference's: a deep sky with a nebula,
// a planet, stars and a measured grid on the floor -- depth for the 3D
// objects to sit in. "paper" is its breakdown board. "dark" is a plain
// near-black with a faint grid for anything that should not compete.
export const Backdrop: React.FC<{theme: string; accent: string}> = ({theme, accent}) => {
  const frame = useCurrentFrame();
  const {width: W, height: H} = useVideoConfig();
  if (theme === 'paper') {
    return (
      <AbsoluteFill
        style={{
          background: '#EFECE6',
          backgroundImage: 'radial-gradient(rgba(0,0,0,.09) 1.6px, transparent 1.6px)',
          backgroundSize: '36px 36px',
        }}
      />
    );
  }
  if (theme === 'dark') {
    return (
      <AbsoluteFill
        style={{
          background: '#0B0C10',
          backgroundImage:
            'linear-gradient(rgba(255,255,255,.045) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.045) 1px, transparent 1px)',
          backgroundSize: '90px 90px',
        }}
      />
    );
  }
  const drift = frame * 0.25;
  const stars = Array.from({length: 120}, (_, i) => {
    const x = random(`sx${i}`) * W;
    const y = random(`sy${i}`) * H * 0.75;
    const r = 0.8 + random(`sr${i}`) * 2.2;
    const tw = 0.45 + 0.55 * Math.abs(Math.sin(frame / (14 + random(`st${i}`) * 30) + i));
    return <circle key={i} cx={x} cy={y} r={r} fill="#fff" opacity={tw * 0.85} />;
  });
  const ticks = [10, 15, 20, 25, 30, 35, 40];
  return (
    <AbsoluteFill style={{background: 'linear-gradient(180deg, #070A1C 0%, #120B2E 45%, #1B0D2A 70%, #090814 100%)'}}>
      {/* nebula */}
      <div
        style={{
          position: 'absolute', left: -W * 0.3, top: H * 0.25, width: W * 1.6, height: H * 0.55,
          background: `radial-gradient(ellipse at 40% 50%, rgba(255,110,40,.42), transparent 55%), radial-gradient(ellipse at 70% 40%, rgba(190,60,255,.35), transparent 60%), radial-gradient(ellipse at 25% 70%, ${accent}33, transparent 55%)`,
          filter: 'blur(20px)',
          transform: `translateX(${Math.sin(frame / 90) * 30}px)`,
        }}
      />
      <svg width={W} height={H} style={{position: 'absolute', inset: 0}}>
        {stars}
      </svg>
      {/* planet */}
      <div
        style={{
          position: 'absolute', left: W * 0.08, top: H * 0.4, width: W * 0.1, height: W * 0.1, borderRadius: '50%',
          background: 'radial-gradient(circle at 35% 30%, #8EA0FF, #2B2F7A 60%, #0B0B25)',
          boxShadow: '0 0 40px rgba(120,140,255,.35)',
          transform: `translateY(${Math.sin(frame / 60) * 8}px)`,
        }}
      />
      {/* measured floor grid */}
      <div style={{position: 'absolute', left: 0, right: 0, bottom: 0, height: H * 0.5, perspective: 900, overflow: 'hidden'}}>
        <div
          style={{
            position: 'absolute', left: -W, right: -W, top: 0, height: H * 1.2,
            transform: 'rotateX(68deg)', transformOrigin: '50% 0%',
            backgroundImage:
              'linear-gradient(rgba(170,150,255,.22) 2px, transparent 2px), linear-gradient(90deg, rgba(170,150,255,.22) 2px, transparent 2px)',
            backgroundSize: '120px 120px',
            backgroundPosition: `0 ${drift}px`,
          }}
        />
      </div>
      {ticks.map((t, i) => (
        <div
          key={t}
          style={{
            position: 'absolute', left: 22, top: H * (0.2 + i * 0.1), color: 'rgba(200,190,255,.45)',
            fontFamily: '"JetBrains Mono", monospace', fontSize: 22,
          }}
        >
          {t}
        </div>
      ))}
    </AbsoluteFill>
  );
};
