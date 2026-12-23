import React from 'react';
import {AbsoluteFill, Composition, registerRoot, useCurrentFrame, interpolate} from 'remotion';

// A deliberately paint-heavy end card: many blurred, shadowed shapes per frame,
// so that each frame costs enough for concurrency to matter.
const EndCard = () => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{background: '#101218', fontFamily: 'sans-serif'}}>
      {new Array(60).fill(0).map((_, i) => (
        <div
          key={i}
          style={{
            position: 'absolute',
            left: ((i * 97 + frame * 3) % 700) - 40,
            top: (i * 53) % 340,
            width: 70,
            height: 70,
            borderRadius: 35,
            background: `hsl(${(i * 29) % 360} 70% 55% / 0.5)`,
            filter: 'blur(6px)',
            boxShadow: '0 12px 30px rgba(0,0,0,0.6)',
          }}
        />
      ))}
      <AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', color: 'white'}}>
        <div style={{fontSize: 64, opacity: interpolate(frame, [0, 20], [0, 1], {extrapolateRight: 'clamp'})}}>
          Halden Kettle
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// The opposite workload: script time on the main thread and almost nothing to paint.
const Computed = () => {
  const frame = useCurrentFrame();
  const end = performance.now() + 80;
  while (performance.now() < end) {
    // stands in for layout or data work that costs 80 ms of CPU per frame
  }
  return <AbsoluteFill style={{background: '#101218', color: 'white', fontSize: 64}}>{frame}</AbsoluteFill>;
};

const Root = () => (
  <>
    <Composition id="EndCard" component={EndCard} durationInFrames={120} fps={24} width={640} height={360} />
    <Composition id="Computed" component={Computed} durationInFrames={120} fps={24} width={640} height={360} />
  </>
);

registerRoot(Root);
