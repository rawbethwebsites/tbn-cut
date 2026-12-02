/**
 * PuzzleHook: the "plot twist" hook. A 3D-looking physics puzzle on a bright blue grid room:
 * a glowing marble drops into a glass spiral tube, rolls round it, the wrong guess ("it keeps curving") is drawn
 * in red, crossed out on "but no", then the marble shoots out in a straight line at the viewer.
 * Pure SVG with our own perspective camera (no three.js), so it renders like every other TBN Cut layer.
 * Render it once as a clip, then use it behind "clip" scenes in a script video (script.py --background).
 * Times are seconds on the voice take, so the picture lands on the words.
 */
import React from "react";
import { AbsoluteFill, CalculateMetadataFunction, Composition, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";

export type PuzzleHookProps = {
  seconds: number; // clip length
  drop: number; // marble falls into the tube
  exit: number; // marble reaches the end of the tube ("the moment it leaves the tube")
  guess: number; // the wrong guess (red curve) draws in ("everyone thinks it keeps curving")
  no: number; // "but no": the guess is crossed out
  shoot: number; // marble leaves along the straight line ("shoots out")
  out: number; // marble is off screen (the cut to the business)
  accent?: string; // the right answer's colour (TBN green)
};

type V3 = [number, number, number];
const W = 1080, H = 1920, F = 1300, CX = W / 2, CY = H * 0.4;
const TUBE_R = 0.24;
const TURNS = 1.6;
const ROT_TARGET = Math.atan2(-0.42, 1); // exit heads toward the camera, a little to the left

// --- the tube: a short vertical inlet, then a flat spiral outward on the floor -------------------------
const spiralPt = (th: number): [number, number] => {
  const r = 0.55 + 0.33 * th;
  return [r * Math.cos(th), r * Math.sin(th)];
};
const TH_END = TURNS * 2 * Math.PI;
const tangentAt = (th: number) => {
  const a = spiralPt(th - 0.001), b = spiralPt(th + 0.001);
  const l = Math.hypot(b[0] - a[0], b[1] - a[1]);
  return [(b[0] - a[0]) / l, (b[1] - a[1]) / l];
};
const tEnd = tangentAt(TH_END);
const PHI = ROT_TARGET - Math.atan2(tEnd[0], tEnd[1]); // rotate so the exit tangent points at the camera
const rot = (x: number, z: number): [number, number] => {
  // rotation keeping atan2(x, z) convention: angle measured from +z toward +x
  const c = Math.cos(PHI), s = Math.sin(PHI);
  return [x * c + z * s, -x * s + z * c];
};
const PATH: V3[] = (() => {
  const pts: V3[] = [];
  const [sx, sz] = rot(...spiralPt(0));
  for (let i = 0; i <= 20; i++) pts.push([sx, 2.6 - (2.6 - TUBE_R) * (i / 20), sz]); // inlet
  for (let i = 1; i <= 420; i++) {
    const [x, z] = rot(...spiralPt((i / 420) * TH_END));
    pts.push([x, TUBE_R, z]);
  }
  return pts;
})();
const CUM = (() => {
  const c = [0];
  for (let i = 1; i < PATH.length; i++) c.push(c[i - 1] + Math.hypot(PATH[i][0] - PATH[i - 1][0], PATH[i][1] - PATH[i - 1][1], PATH[i][2] - PATH[i - 1][2]));
  return c;
})();
const INLET_LEN = CUM[20];
const TOTAL = CUM[CUM.length - 1];
const at = (d: number): V3 => {
  d = Math.max(0, Math.min(TOTAL, d));
  let i = 1;
  while (i < CUM.length - 1 && CUM[i] < d) i++;
  const k = (d - CUM[i - 1]) / Math.max(1e-6, CUM[i] - CUM[i - 1]);
  const a = PATH[i - 1], b = PATH[i];
  return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];
};
const EXIT = PATH[PATH.length - 1];
// the middle of everything on the floor (spiral + exit), so the whole puzzle sits centred in a 9:16 frame
const MID: V3 = (() => {
  const xs = PATH.map((q) => q[0]), zs = PATH.map((q) => q[2]);
  return [(Math.min(...xs) + Math.max(...xs)) / 2, 0, (Math.min(...zs) + Math.max(...zs)) / 2];
})();
const DIR: [number, number] = [Math.sin(ROT_TARGET), Math.cos(ROT_TARGET)];
// the wrong guess: the spiral just keeps curving past the exit
const GUESS: V3[] = Array.from({ length: 60 }, (_, i) => {
  const [x, z] = rot(...spiralPt(TH_END + (i / 59) * 1.5));
  return [x, TUBE_R, z];
});

// --- camera ------------------------------------------------------------------------------------------
type Cam = { pos: V3; look: V3 };
const project = (p: V3, cam: Cam): { x: number; y: number; d: number } | null => {
  const f = norm(sub(cam.look, cam.pos));
  const r = norm(cross(f, [0, 1, 0]));
  const u = cross(r, f);
  const v = sub(p, cam.pos);
  const d = dot(v, f);
  if (d < 0.2) return null;
  return { x: CX + (F * dot(v, r)) / d, y: CY - (F * dot(v, u)) / d, d };
};
const sub = (a: V3, b: V3): V3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a: V3, b: V3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a: V3, b: V3): V3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a: V3): V3 => {
  const l = Math.hypot(...a);
  return [a[0] / l, a[1] / l, a[2] / l];
};

const polyline = (pts: V3[], cam: Cam) =>
  pts.map((p) => project(p, cam)).filter(Boolean).map((q) => `${q!.x.toFixed(1)},${q!.y.toFixed(1)}`).join(" ");

const Floor: React.FC<{ cam: Cam }> = ({ cam }) => {
  const lines: React.ReactNode[] = [];
  const N = 14, S = 1.0;
  for (let i = -N; i <= N; i++) {
    for (const [a, b] of [[[i * S, 0, -N * S], [i * S, 0, N * S]], [[-N * S, 0, i * S], [N * S, 0, i * S]]] as [V3, V3][]) {
      const seg: V3[] = Array.from({ length: 16 }, (_, k) => [a[0] + ((b[0] - a[0]) * k) / 15, 0, a[2] + ((b[2] - a[2]) * k) / 15]);
      lines.push(<polyline key={`${i}-${a[0]}-${a[2]}`} points={polyline(seg, cam)} fill="none" stroke="#9CC4FF" strokeOpacity={0.55} strokeWidth={2.2} />);
    }
  }
  return <>{lines}</>;
};

// Drawn as a few long strokes (not hundreds of short ones), so see-through layers don't stack into ribs.
const CHUNK = 24;
const Tube: React.FC<{ cam: Cam; shadow?: boolean }> = ({ cam, shadow }) => {
  const parts: React.ReactNode[] = [];
  const layers: React.ReactNode[][] = [[], [], []];
  for (let c = 0; c < PATH.length - 1; c += CHUNK) {
    const pts = PATH.slice(c, Math.min(PATH.length, c + CHUNK + 1)).map((q) => (shadow ? ([q[0] + 0.12, 0, q[2] + 0.1] as V3) : q));
    const mid = project(pts[Math.floor(pts.length / 2)], cam);
    if (!mid) continue;
    const w = (2 * TUBE_R * F) / mid.d;
    const line = polyline(pts, cam);
    if (shadow) {
      parts.push(<polyline key={c} points={line} fill="none" stroke="#061A6B" strokeOpacity={0.35} strokeWidth={w * 1.1} strokeLinecap="round" strokeLinejoin="round" />);
      continue;
    }
    // the highlight sits on the side of the tube facing up-left, whichever way the tube runs on screen
    const a = project(pts[0], cam), b = project(pts[pts.length - 1], cam);
    let ox = 0, oy = -1;
    if (a && b) {
      const sl = Math.hypot(b.x - a.x, b.y - a.y) || 1;
      ox = -(b.y - a.y) / sl;
      oy = (b.x - a.x) / sl;
      if (ox + oy > 0) { ox = -ox; oy = -oy; }
    }
    layers[0].push(<polyline key={c} points={line} fill="none" stroke="#2A4BB8" strokeWidth={w} strokeLinecap="round" strokeLinejoin="round" />);
    layers[1].push(<polyline key={c} points={line} fill="none" stroke="#A9C6FF" strokeWidth={w * 0.62} strokeLinecap="round" strokeLinejoin="round" />);
    layers[2].push(<polyline key={c} points={line} fill="none" stroke="#FFFFFF" strokeOpacity={0.85} strokeWidth={w * 0.14} strokeLinecap="round"
                             strokeLinejoin="round" transform={`translate(${ox * w * 0.2},${oy * w * 0.2})`} />);
  }
  // layer by layer (all edges, then all bodies, then all highlights) so the pieces join without seams
  return <g filter={shadow ? "url(#soft)" : undefined}>{parts}{layers[0]}{layers[1]}{layers[2]}</g>;
};

const Marble: React.FC<{ p: V3; cam: Cam; glow: number }> = ({ p, cam, glow }) => {
  const q = project(p, cam);
  if (!q) return null;
  const r = (TUBE_R * 0.9 * F) / q.d;
  return (
    <g>
      <circle cx={q.x} cy={q.y} r={r * (2.6 + glow)} fill="url(#glow)" />
      <circle cx={q.x} cy={q.y} r={r} fill="url(#ball)" />
      <circle cx={q.x - r * 0.3} cy={q.y - r * 0.35} r={r * 0.28} fill="#FFFFFF" opacity={0.85} />
    </g>
  );
};

export const PuzzleHook: React.FC<PuzzleHookProps> = (p) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const accent = p.accent ?? "#41B06E";
  const ease = Easing.bezier(0.45, 0, 0.55, 1);

  // camera: a slow orbit while it rolls, then it drops low and pushes in as the marble comes at us
  const yaw = interpolate(t, [0, p.exit], [-0.35, 0.12], { extrapolateRight: "clamp", easing: ease });
  const low = interpolate(t, [p.exit - 0.6, p.shoot + 0.4], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease });
  const dist = interpolate(low, [0, 1], [8.8, 6.4]);
  const height = interpolate(low, [0, 1], [6.6, 3.4]);
  const cam: Cam = {
    pos: [Math.sin(yaw) * dist, height, Math.cos(yaw) * dist],
    look: [MID[0] + (EXIT[0] - MID[0]) * low * 0.6, 0, MID[2] + (EXIT[2] - MID[2]) * low * 0.6],
  };

  // the marble: falls in, rolls the spiral (a touch faster as it nears the end), then the straight run
  let pos: V3;
  if (t < p.drop + 0.6) {
    pos = at(interpolate(t, [p.drop, p.drop + 0.6], [0, INLET_LEN], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.in(Easing.quad) }));
  } else if (t < p.exit) {
    pos = at(interpolate(t, [p.drop + 0.6, p.exit], [INLET_LEN, TOTAL], { easing: Easing.bezier(0.3, 0.1, 0.7, 1) }));
  } else {
    const run = interpolate(t, [p.shoot, p.out], [0, 13], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.in(Easing.cubic) });
    pos = [EXIT[0] + DIR[0] * run, TUBE_R, EXIT[2] + DIR[1] * run];
  }

  // the wrong guess (red), crossed out on "but no"; the right answer (green) draws as it leaves
  const guessIn = interpolate(t, [p.guess, p.guess + 0.9], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const guessOut = interpolate(t, [p.no + 0.35, p.no + 0.9], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const crossIn = interpolate(t, [p.no, p.no + 0.25], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const shake = t > p.no && t < p.no + 0.35 ? Math.sin(t * 90) * 10 : 0;
  const lineIn = interpolate(t, [p.exit - 0.2, p.shoot + 0.3], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const STRAIGHT: V3[] = Array.from({ length: 30 }, (_, i) => [EXIT[0] + DIR[0] * i * 0.4 * lineIn, 0.02, EXIT[2] + DIR[1] * i * 0.4 * lineIn]);
  const guessPts = GUESS.slice(0, Math.max(2, Math.round(GUESS.length * guessIn)));
  const gEnd = project(guessPts[guessPts.length - 1], cam);
  const gMid = project(GUESS[Math.round(GUESS.length * 0.55)], cam);
  const flash = interpolate(t, [p.out - 0.25, p.out - 0.05, p.out + 0.1], [0, 0.9, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const enter = interpolate(t, [0, 0.35], [0, 1], { extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ background: "linear-gradient(180deg, #2E6BFF 0%, #1A4DF0 45%, #0C2FB5 100%)", opacity: enter }}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`}>
        <defs>
          <radialGradient id="ball" cx="35%" cy="30%" r="75%">
            <stop offset="0%" stopColor="#FFF6D6" />
            <stop offset="45%" stopColor="#FFB23E" />
            <stop offset="100%" stopColor="#C2410C" />
          </radialGradient>
          <radialGradient id="glow">
            <stop offset="0%" stopColor="#FFC56B" stopOpacity={0.75} />
            <stop offset="100%" stopColor="#FF8A00" stopOpacity={0} />
          </radialGradient>
          <linearGradient id="haze" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#2E6BFF" stopOpacity={1} />
            <stop offset="22%" stopColor="#2E6BFF" stopOpacity={0} />
          </linearGradient>
          <filter id="soft"><feGaussianBlur stdDeviation="10" /></filter>
        </defs>
        <Floor cam={cam} />
        <rect x={0} y={0} width={W} height={H} fill="url(#haze)" />
        <Tube cam={cam} shadow />
        {/* the right answer: straight, along the tangent */}
        {lineIn > 0 ? <polyline points={polyline(STRAIGHT, cam)} fill="none" stroke={accent} strokeWidth={9} strokeDasharray="26 18" strokeLinecap="round" /> : null}
        {/* the wrong guess */}
        {guessIn > 0 && guessOut > 0 ? (
          <g opacity={guessOut} transform={`translate(${shake},0)`}>
            <polyline points={polyline(guessPts, cam)} fill="none" stroke="#FF3B3B" strokeWidth={9} strokeDasharray="22 16" strokeLinecap="round" />
            {gEnd && crossIn === 0 ? <text x={gEnd.x + 26} y={gEnd.y + 22} fontFamily="Poppins, sans-serif" fontWeight={900} fontSize={110} fill="#FF3B3B">?</text> : null}
            {gMid && crossIn > 0 ? (
              <g transform={`translate(${gMid.x},${gMid.y}) scale(${crossIn})`}>
                <line x1={-60} y1={-60} x2={60} y2={60} stroke="#FF3B3B" strokeWidth={22} strokeLinecap="round" />
                <line x1={60} y1={-60} x2={-60} y2={60} stroke="#FF3B3B" strokeWidth={22} strokeLinecap="round" />
              </g>
            ) : null}
          </g>
        ) : null}
        <Tube cam={cam} />
        <Marble p={pos} cam={cam} glow={t > p.shoot ? 1.2 : 0} />
      </svg>
      <AbsoluteFill style={{ background: "#FFFFFF", opacity: flash }} />
    </AbsoluteFill>
  );
};

const calculateMetadata: CalculateMetadataFunction<PuzzleHookProps> = ({ props }) => ({
  durationInFrames: Math.max(30, Math.round(props.seconds * 30)),
});

export const PuzzleHookComposition: React.FC = () => (
  <Composition id="TBNPuzzleHook" component={PuzzleHook} durationInFrames={330} fps={30} width={W} height={H}
    defaultProps={{ seconds: 10.9, drop: 0.25, exit: 8.2, guess: 4.3, no: 6.68, shoot: 8.5, out: 10.6 } as PuzzleHookProps}
    calculateMetadata={calculateMetadata} />
);
