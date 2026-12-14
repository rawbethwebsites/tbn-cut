import React from "react";
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { fontFamily } from "./fonts";
import { Style } from "./types";

/**
 * Hand-drawn explainers for vlogs (gym vlog v2, 26 Nov 2026): every line is an SVG path that draws itself in,
 * on a dark glass card, so the viewer learns what the move is and why while the footage keeps playing.
 * kind: chapter | zercher | lever | body | modes | adapt | functional | tally | plan | clock | anniversary
 */
export type DrawBeat = {
  type: "draw"; s: number; e: number; text: string; kind: string;
  sub?: string; items?: string[]; at?: number[]; n?: number; place?: "top" | "mid";
};

const W = "#FFFFFF";
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

/** 0..1 draw progress for an element that starts `d` frames in and takes `len` frames. */
const useDraw = () => {
  const frame = useCurrentFrame();
  return (d: number, len = 16) => interpolate(frame - d, [0, len], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
};

/** A stroke that draws itself in. `L` = rough path length (only needs to be >= the real length). */
const Ink: React.FC<{ d: string; p: number; color?: string; w?: number; L?: number; fill?: string; dash?: boolean }> = ({
  d, p, color = W, w = 9, L = 1400, fill = "none", dash,
}) => (
  <path d={d} fill={fill} stroke={color} strokeWidth={w} strokeLinecap="round" strokeLinejoin="round"
        strokeDasharray={dash ? "18 22" : L} strokeDashoffset={dash ? 0 : L * (1 - p)} opacity={dash ? p : 1} />
);

const Label: React.FC<{ x: number; y: number; p: number; size?: number; color?: string; anchor?: "start" | "middle" | "end"; children: React.ReactNode; font: string }> = ({
  x, y, p, size = 40, color = W, anchor = "middle", children, font,
}) => (
  <text x={x} y={y + (1 - p) * 20} fontFamily={font} fontWeight={900} fontSize={size} fill={color} textAnchor={anchor}
        opacity={p} letterSpacing={1.5}>{children}</text>
);

/** Stick figure from joint points. */
type Pt = [number, number];
const fig = (j: { head: Pt; neck: Pt; hip: Pt; knee: Pt; foot: Pt; elbow: Pt; hand: Pt; knee2?: Pt; foot2?: Pt }) => {
  const P = (a: Pt) => `${a[0]} ${a[1]}`;
  return {
    head: j.head,
    body: `M${P(j.neck)} L${P(j.hip)} L${P(j.knee)} L${P(j.foot)}` + (j.knee2 && j.foot2 ? ` M${P(j.hip)} L${P(j.knee2)} L${P(j.foot2)}` : ""),
    arm: `M${P(j.neck)} L${P(j.elbow)} L${P(j.hand)}`,
  };
};

const Card: React.FC<{ style: Style; dur: number; place?: "top" | "mid"; h?: number; children: React.ReactNode }> = ({ style, dur, place = "top", h = 760, children }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 14, stiffness: 170, mass: 0.7 } });
  const exit = interpolate(frame, [dur - 9, dur], [1, 0], clamp);
  return (
    <AbsoluteFill style={{ justifyContent: place === "mid" ? "center" : "flex-start", alignItems: "center", paddingTop: place === "mid" ? 0 : 150 }}>
      <div style={{ width: 960, height: h, borderRadius: 44, transformOrigin: "top center", background: "rgba(12,16,28,0.80)", border: `4px solid ${style.accent}`,
                    boxShadow: "0 30px 80px rgba(0,0,0,0.45)", overflow: "hidden", position: "relative",
                    opacity: exit, transform: `translateY(${interpolate(enter, [0, 1], [-80, 0])}px) scale(${0.86 * interpolate(enter, [0, 1], [0.92, 1])})` }}>
        <svg width={960} height={h} viewBox={`0 0 960 ${h}`}>{children}</svg>
      </div>
    </AbsoluteFill>
  );
};

/** Exercise title: lower card with a number, the move, and the muscles it hits. */
const Chapter: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const font = fontFamily(style.font);
  const enter = spring({ frame, fps, config: { damping: 13, stiffness: 190, mass: 0.6 } });
  const exit = interpolate(frame, [dur - 9, dur], [1, 0], clamp);
  const line = interpolate(frame, [6, 22], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  return (
    <AbsoluteFill style={{ justifyContent: "flex-start", alignItems: "flex-start", padding: "170px 0 0 60px", opacity: exit }}>
      <div style={{ transform: `translateX(${interpolate(enter, [0, 1], [-500, 0])}px)` }}>
        <div style={{ display: "inline-block", background: style.boxBg ?? style.accent, color: style.boxInk ?? style.ink, border: style.boxBorder ? `3px solid ${style.boxBorder}` : undefined, fontFamily: font, fontWeight: 900, fontSize: 36,
                      letterSpacing: 6, padding: "8px 22px", borderRadius: 10 }}>{b.sub ?? `EXERCISE ${String(b.n ?? 1).padStart(2, "0")}`}</div>
        <div style={{ fontFamily: font, fontWeight: 900, fontSize: 92, lineHeight: 1.0, color: W, marginTop: 14, maxWidth: 900,
                      textShadow: "0 6px 30px rgba(0,0,0,0.7)" }}>{b.text}</div>
        <div style={{ height: 10, width: 520 * line, background: style.accent, borderRadius: 5, marginTop: 14 }} />
        <div style={{ display: "flex", gap: 14, marginTop: 20, flexWrap: "wrap", maxWidth: 940 }}>
          {(b.items ?? []).map((it, i) => {
            const p = spring({ frame: frame - 14 - i * 6, fps, config: { damping: 12, stiffness: 220, mass: 0.6 } });
            return (
              <div key={i} style={{ fontFamily: font, fontWeight: 800, fontSize: 34, color: W, background: "rgba(12,16,28,0.78)",
                                    border: `3px solid ${style.accent}`, borderRadius: 40, padding: "6px 22px", opacity: p,
                                    transform: `scale(${interpolate(p, [0, 1], [0.6, 1])})` }}>{it}</div>
            );
          })}
        </div>
      </div>
    </AbsoluteFill>
  );
};

/** Back squat vs Zercher squat: where the bar sits moves your balance. */
const Zercher: React.FC<{ style: Style; dur: number }> = ({ style, dur }) => {
  const dr = useDraw();
  const font = fontFamily(style.font);
  const A = style.accent, R = "#FF5A5F";
  // left: back squat, torso leans forward, bar behind the neck
  const back = fig({ head: [215, 250], neck: [240, 300], hip: [170, 450], knee: [270, 500], foot: [215, 620], elbow: [205, 330], hand: [245, 290] });
  // right: zercher, upright torso, bar in the crook of the elbows in front
  const zer = fig({ head: [690, 230], neck: [690, 285], hip: [660, 450], knee: [770, 500], foot: [700, 620], elbow: [760, 380], hand: [735, 330] });
  return (
    <Card style={style} dur={dur}>
      <Label x={480} y={80} p={dr(0, 10)} size={46} font={font}>WHERE THE BAR SITS</Label>
      {/* divider */}
      <Ink d="M480 120 L480 690" p={dr(4)} w={4} color="rgba(255,255,255,0.35)" />
      {/* floor */}
      <Ink d="M60 625 L420 625 M540 625 L900 625" p={dr(6)} w={5} color="rgba(255,255,255,0.5)" />
      {/* back squat */}
      <circle cx={back.head[0]} cy={back.head[1]} r={34} fill="none" stroke={W} strokeWidth={9} opacity={dr(8, 8)} />
      <Ink d={back.body} p={dr(10)} />
      <Ink d={back.arm} p={dr(14)} />
      <Ink d="M150 300 L330 300" p={dr(18)} w={14} color={R} />
      <circle cx={150} cy={300} r={22} fill={R} opacity={dr(20, 6)} /><circle cx={330} cy={300} r={22} fill={R} opacity={dr(20, 6)} />
      {/* lean arrow */}
      <Ink d="M300 230 Q360 260 370 340" p={dr(26)} w={7} color={R} />
      <Ink d="M350 330 L370 345 L385 320" p={dr(32, 8)} w={7} color={R} />
      <Label x={240} y={690} p={dr(30, 10)} size={34} color={R} font={font}>BAR ON BACK</Label>
      <Label x={240} y={732} p={dr(34, 10)} size={28} font={font}>PULLS YOU FORWARD</Label>
      {/* zercher */}
      <circle cx={zer.head[0]} cy={zer.head[1]} r={34} fill="none" stroke={W} strokeWidth={9} opacity={dr(40, 8)} />
      <Ink d={zer.body} p={dr(42)} />
      <Ink d={zer.arm} p={dr(46)} />
      <Ink d="M650 375 L880 375" p={dr(50)} w={14} color={A} />
      <circle cx={650} cy={375} r={22} fill={A} opacity={dr(52, 6)} /><circle cx={880} cy={375} r={22} fill={A} opacity={dr(52, 6)} />
      {/* balance line: straight down through the middle of the foot */}
      <Ink d="M705 160 L705 625" p={dr(58)} dash color={A} w={6} />
      <Label x={720} y={690} p={dr(62, 10)} size={34} color={A} font={font}>BAR IN ELBOWS</Label>
      <Label x={720} y={732} p={dr(66, 10)} size={28} font={font}>UPRIGHT · DEEPER SQUAT</Label>
    </Card>
  );
};

/** One-arm bar hold: the bar is a lever, your grip, forearm and core stop it tipping. */
const Lever: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const dr = useDraw();
  const font = fontFamily(style.font);
  const A = style.accent;
  const f = fig({ head: [300, 200], neck: [300, 255], hip: [300, 440], knee: [285, 530], foot: [280, 625], elbow: [350, 345], hand: [380, 430],
                  knee2: [330, 530], foot2: [340, 625] });
  const tilt = Math.sin(frame / 7) * 2.5 * (1 - dr(30, 30));
  // 3-second hold counter ring (counts with the coach: "hold it, one, two, three, move")
  const holds = b.at ?? [];
  const k = holds.filter((x) => x * fps <= frame).length;
  const since = k ? frame - holds[k - 1] * fps : 0;
  const ring = k ? Math.min(1, since / (3 * fps)) : 0;
  const C = 2 * Math.PI * 80;
  return (
    <Card style={style} dur={dur}>
      <Label x={480} y={80} p={dr(0, 10)} size={46} font={font}>{b.text}</Label>
      <Ink d="M80 625 L880 625" p={dr(4)} w={5} color="rgba(255,255,255,0.5)" />
      <circle cx={f.head[0]} cy={f.head[1]} r={34} fill="none" stroke={W} strokeWidth={9} opacity={dr(6, 8)} />
      <Ink d={f.body} p={dr(8)} />
      <Ink d={f.arm} p={dr(12)} />
      <g transform={`rotate(${tilt} 380 430)`}>
        <Ink d="M150 430 L620 430" p={dr(16)} w={14} color={A} />
        <rect x={130} y={392} width={26} height={76} rx={8} fill={A} opacity={dr(20, 6)} />
        <rect x={604} y={392} width={26} height={76} rx={8} fill={A} opacity={dr(20, 6)} />
      </g>
      {/* what's working */}
      {(b.items ?? ["GRIP", "FOREARM", "CORE"]).map((it, i) => {
        const y = [430, 320, 360][i] ?? 300 + i * 60;
        const x = [380, 340, 300][i] ?? 300;
        const p = dr(26 + i * 8, 10);
        return (
          <g key={i}>
            <circle cx={x} cy={y} r={16} fill="none" stroke="#FFD23F" strokeWidth={6} opacity={p} />
            <Ink d={`M${x + 16} ${y} L${720 - 40} ${180 + i * 70}`} p={p} w={4} color="#FFD23F" />
            <Label x={700} y={192 + i * 70} p={p} size={38} anchor="start" color="#FFD23F" font={font}>{it}</Label>
          </g>
        );
      })}
      {holds.length ? (
        <g opacity={dr(40, 10)}>
          <circle cx={780} cy={500} r={80} fill="none" stroke="rgba(255,255,255,0.2)" strokeWidth={14} />
          <circle cx={780} cy={500} r={80} fill="none" stroke={A} strokeWidth={14} strokeLinecap="round"
                  strokeDasharray={C} strokeDashoffset={C * (1 - ring)} transform="rotate(-90 780 500)" />
          <text x={780} y={520} textAnchor="middle" fontFamily={font} fontWeight={900} fontSize={60} fill={W}>{k ? Math.min(3, Math.floor(since / fps) + 1) : 0}s</text>
          <text x={780} y={612} textAnchor="middle" fontFamily={font} fontWeight={900} fontSize={28} fill={W}>{k ? `HOLD ${k}` : "HOLD"}</text>
        </g>
      ) : null}
    </Card>
  );
};

/** Body outline; zones light up as they're named (arms, core, legs). */
const Body: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const dr = useDraw();
  const font = fontFamily(style.font);
  const A = style.accent;
  const at = (b.at ?? [0.3, 1.2, 2.2]).map((x) => x * fps);
  const on = (i: number) => interpolate(frame - at[i], [0, 8], [0, 1], clamp);
  const outline = "M480 110 a55 55 0 1 1 0.1 0 M430 215 L530 215 Q600 225 615 290 L660 470 L630 480 L585 320 L575 480 L590 690 L540 690 L480 480 L420 690 L370 690 L385 480 L375 320 L330 480 L300 470 L345 290 Q360 225 430 215 Z";
  const zones = [
    { d: "M345 290 L300 470 L330 480 L375 320 Z M615 290 L660 470 L630 480 L585 320 Z", label: "ARMS", x: 170, y: 380 },
    { d: "M395 300 L565 300 L575 480 L385 480 Z", label: "CORE", x: 790, y: 380 },
    { d: "M385 480 L575 480 L590 690 L540 690 L480 500 L420 690 L370 690 Z", label: "LEGS", x: 790, y: 620 },
  ];
  return (
    <Card style={style} dur={dur}>
      <Label x={480} y={70} p={dr(0, 10)} size={44} font={font}>{b.text}</Label>
      {zones.map((z, i) => <path key={i} d={z.d} fill={A} opacity={0.85 * on(i)} />)}
      <Ink d={outline} p={dr(4, 26)} w={7} L={3200} />
      {zones.map((z, i) => (
        <Label key={i} x={z.x} y={z.y} p={on(i)} size={50} color={A} font={font}>{(b.items ?? [])[i] ?? z.label}</Label>
      ))}
    </Card>
  );
};

/** Four ways to train, ticking in as they're said. */
const Modes: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const dr = useDraw();
  const font = fontFamily(style.font);
  const A = style.accent;
  const items = b.items ?? [];
  const at = (b.at ?? items.map((_, i) => 0.5 + i)).map((x) => x * fps);
  // tiny drawn icons, one per tile
  const icons = [
    "M-50 0 L50 0 M-50 -25 L-50 25 M50 -25 L50 25 M-20 -40 L-20 40 M20 -40 L20 40", // two bars side by side (superset)
    "M-60 20 Q-30 -40 0 20 T60 20", // wave (endurance)
    "M-50 30 L-50 10 M-25 30 L-25 0 M0 30 L0 -10 M25 30 L25 -20 M50 30 L50 -30", // many small bars (frequency)
    "M-60 0 L60 0 M-60 -40 L-60 40 M-45 -30 L-45 30 M45 -30 L45 30 M60 -40 L60 40", // heavy bar (strength)
  ];
  return (
    <Card style={style} dur={dur}>
      <Label x={480} y={80} p={dr(0, 10)} size={44} font={font}>{b.text}</Label>
      {items.map((it, i) => {
        const p = interpolate(frame - at[i], [0, 12], [0, 1], { ...clamp, easing: Easing.out(Easing.back(1.6)) });
        const x = 60 + (i % 2) * 430, y = 130 + Math.floor(i / 2) * 300;
        const [name, note] = it.split("|");
        return (
          <g key={i} opacity={p} transform={`translate(${x} ${y + (1 - p) * 30})`}>
            <rect width={410} height={270} rx={28} fill="rgba(255,255,255,0.06)" stroke={A} strokeWidth={5} />
            <g transform="translate(205 85)"><Ink d={icons[i % 4]} p={p} w={9} color={A} L={600} /></g>
            <text x={205} y={185} textAnchor="middle" fontFamily={font} fontWeight={900} fontSize={42} fill={W}>{name}</text>
            {note ? <text x={205} y={232} textAnchor="middle" fontFamily={font} fontWeight={700} fontSize={27} fill="rgba(255,255,255,0.75)">{note}</text> : null}
          </g>
        );
      })}
    </Card>
  );
};

/** Same workout plateaus; changing it keeps the body adapting. */
const Adapt: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const dr = useDraw();
  const font = fontFamily(style.font);
  const A = style.accent;
  const same = dr(14, 40), change = dr(44, 46);
  return (
    <Card style={style} dur={dur}>
      <Label x={480} y={80} p={dr(0, 10)} size={44} font={font}>{b.text}</Label>
      <Ink d="M110 140 L110 620 L880 620" p={dr(4, 14)} w={6} color="rgba(255,255,255,0.7)" />
      <Label x={70} y={380} p={dr(8, 10)} size={28} font={font}><tspan>GAINS</tspan></Label>
      <Label x={860} y={665} p={dr(8, 10)} size={28} anchor="end" font={font}>WEEKS →</Label>
      {/* same workout: rises then flattens */}
      <Ink d="M115 600 C230 470 330 430 440 425 S700 422 860 420" p={same} w={10} color="#FF5A5F" L={1200} />
      <Label x={860} y={475} p={dr(40, 10)} size={32} anchor="end" color="#FF5A5F" font={font}>SAME WORKOUT · STUCK</Label>
      {/* changing it: steps up every time the workout changes */}
      <Ink d="M115 600 C200 500 260 470 320 470 C380 470 380 380 470 370 C560 360 560 280 650 270 C740 260 740 175 860 165" p={change} w={10} color={A} L={1400} />
      {[320, 470, 650].map((x, i) => (
        <circle key={i} cx={x} cy={[470, 370, 270][i]} r={14} fill={W} opacity={interpolate(change, [0.25 + i * 0.25, 0.3 + i * 0.25], [0, 1], clamp)} />
      ))}
      <Label x={860} y={140} p={dr(86, 10)} size={32} anchor="end" color={A} font={font}>KEEP CHANGING IT</Label>
    </Card>
  );
};

/** Functional strength: lift the way real life asks you to. */
const Functional: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const frame = useCurrentFrame();
  const dr = useDraw();
  const font = fontFamily(style.font);
  const A = style.accent;
  const lift = interpolate(Math.sin(frame / 14), [-1, 1], [0, 1]);
  const hip: Pt = [430, 420 - lift * 20], knee: Pt = [520, 520 - lift * 20], neck: Pt = [480 - (1 - lift) * 70, 270 + (1 - lift) * 70];
  const box = 470 - lift * 120;
  const f = fig({ head: [neck[0] - 5, neck[1] - 55], neck, hip, knee, foot: [470, 625], elbow: [neck[0] + 50, (neck[1] + box) / 2], hand: [520, box] });
  return (
    <Card style={style} dur={dur}>
      <Label x={480} y={80} p={dr(0, 10)} size={44} font={font}>{b.text}</Label>
      <Ink d="M80 625 L880 625" p={dr(4)} w={5} color="rgba(255,255,255,0.5)" />
      <rect x={480} y={box - 10} width={140} height={110} rx={12} fill="none" stroke={A} strokeWidth={9} opacity={dr(8, 8)} />
      <circle cx={f.head[0]} cy={f.head[1]} r={34} fill="none" stroke={W} strokeWidth={9} opacity={dr(10, 8)} />
      <Ink d={f.body} p={dr(12)} />
      <Ink d={f.arm} p={dr(14)} />
      <Label x={800} y={300} p={dr(24, 10)} size={36} color={A} font={font}>BOX · BAG ·</Label>
      <Label x={800} y={345} p={dr(28, 10)} size={36} color={A} font={font}>A PERSON</Label>
      <Label x={480} y={700} p={dr(34, 10)} size={34} font={font}>{b.sub ?? "TRAIN FOR REAL LIFE, NOT JUST THE GYM"}</Label>
    </Card>
  );
};

/** Team tally: 10 boxers, 5 + 5, and the medals they brought home. */
const Tally: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const dr = useDraw();
  const font = fontFamily(style.font);
  const at = (b.at ?? [0.5, 2, 4, 6]).map((x) => x * fps);
  const step = (i: number) => interpolate(frame - at[i], [0, 10], [0, 1], clamp);
  // medal colour per boxer slot: 5 women (3 gold, 1 silver, 1 none), 5 men (1 medal, 4 none)
  const G = "#FFC83D", S = "#D7DDE5", M = "#E08A3C";
  const women = [G, G, G, S, ""], men = [M, "", "", "", ""];
  const person = (x: number, y: number, p: number, medal: string, mp: number, key: string) => (
    <g key={key} opacity={p} transform={`translate(${x} ${y})`}>
      <circle cx={0} cy={-40} r={26} fill="none" stroke={W} strokeWidth={7} />
      <path d="M-38 50 Q-38 -8 0 -8 Q38 -8 38 50" fill="none" stroke={W} strokeWidth={7} strokeLinecap="round" />
      {medal ? (
        <g opacity={mp} transform={`scale(${interpolate(mp, [0, 1], [2, 1])})`}>
          <path d="M-12 -2 L0 22 L12 -2" stroke="#FF5A5F" strokeWidth={5} fill="none" />
          <circle cx={0} cy={34} r={16} fill={medal} />
        </g>
      ) : null}
    </g>
  );
  return (
    <Card style={style} dur={dur}>
      <Label x={480} y={80} p={dr(0, 10)} size={44} font={font}>{b.text}</Label>
      <Label x={110} y={210} p={step(1)} size={32} anchor="start" font={font}>5 GIRLS</Label>
      <Label x={110} y={470} p={step(1)} size={32} anchor="start" font={font}>5 GUYS</Label>
      {women.map((m, i) => person(160 + i * 160, 330, step(0), m, step(3), `w${i}`))}
      {men.map((m, i) => person(160 + i * 160, 590, step(0), m, step(2), `m${i}`))}
      <Label x={480} y={720} p={step(3)} size={36} color={G} font={font}>3 GOLD · 1 SILVER · 1 MEDAL FROM THE GUYS</Label>
    </Card>
  );
};

/** "Everyone has a plan until they get punched in the face." The plan arrow, then the punch scrambles it. */
const Plan: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const dr = useDraw();
  const font = fontFamily(style.font);
  const A = style.accent, R = "#FF5A5F";
  const hit = (b.at?.[0] ?? 1.6) * fps;
  const after = frame - hit;
  const shake = after > 0 && after < 10 ? Math.sin(after * 2.2) * (10 - after) * 2 : 0;
  const scr = interpolate(after, [0, 16], [0, 1], clamp);
  return (
    <Card style={style} dur={dur}>
      <g transform={`translate(${shake} 0)`}>
        <Label x={480} y={80} p={dr(0, 10)} size={44} font={font}>{b.text}</Label>
        <Label x={150} y={420} p={dr(4, 10)} size={34} color={A} font={font}>CORNER</Label>
        <Label x={810} y={420} p={dr(4, 10)} size={34} color={A} font={font}>THE WIN</Label>
        {/* the plan: a clean arrow */}
        <g opacity={1 - scr}>
          <Ink d="M220 360 C380 240 580 240 740 360" p={dr(8, 22)} w={10} color={A} L={800} />
          <Ink d="M705 345 L742 362 L728 322" p={dr(28, 8)} w={10} color={A} />
          <Label x={480} y={230} p={dr(16, 10)} size={36} font={font}>THE PLAN</Label>
        </g>
        {/* after the punch: scribble */}
        <Ink d="M220 360 C260 300 330 420 360 330 S430 230 470 380 S540 470 560 300 S620 260 600 420 S700 380 660 300" p={scr} w={10} color={R} L={1600} />
        <Label x={480} y={560} p={scr} size={64} color={R} font={font}>BAM.</Label>
        <Label x={480} y={640} p={interpolate(after, [12, 24], [0, 1], clamp)} size={36} font={font}>{b.sub ?? "EVERYTHING HE TRAINED FOR, GONE"}</Label>
      </g>
      {/* fist flying in */}
      {after > -8 && after < 18 ? (
        <g transform={`translate(${interpolate(after, [-8, 0], [1100, 470], clamp)} 330) scale(${after > 0 ? 1 + after * 0.04 : 1})`} opacity={interpolate(after, [6, 18], [1, 0], clamp)}>
          <rect x={-70} y={-55} width={140} height={110} rx={40} fill={W} />
          <path d="M-30 -55 L-30 0 M10 -55 L10 0 M50 -45 L50 0" stroke="#141E46" strokeWidth={8} strokeLinecap="round" />
        </g>
      ) : null}
    </Card>
  );
};

/** Little day-vlog clock stamp (top left). */
const Clock: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const font = fontFamily(style.font);
  const p = spring({ frame, fps, config: { damping: 14, stiffness: 200, mass: 0.6 } });
  const exit = interpolate(frame, [dur - 8, dur], [1, 0], clamp);
  const [hh, mm] = b.text.split(":").map(Number);
  const ha = ((hh % 12) + mm / 60) * 30, ma = mm * 6;
  return (
    <AbsoluteFill style={{ justifyContent: "flex-start", alignItems: "flex-end", padding: "60px 50px 0 0", opacity: exit }}>
      <div style={{ display: "flex", alignItems: "center", gap: 14, background: "rgba(12,16,28,0.78)", borderRadius: 40, padding: "10px 24px 10px 12px",
                    transform: `translateY(${interpolate(p, [0, 1], [-60, 0])}px)` }}>
        <svg width={58} height={58} viewBox="-30 -30 60 60">
          <circle r={25} fill="none" stroke={style.accent} strokeWidth={5} />
          <line x1={0} y1={0} x2={0} y2={-13} stroke={W} strokeWidth={5} strokeLinecap="round" transform={`rotate(${ha})`} />
          <line x1={0} y1={0} x2={0} y2={-20} stroke={W} strokeWidth={4} strokeLinecap="round" transform={`rotate(${ma + frame * 0.5})`} />
        </svg>
        <span style={{ fontFamily: font, fontWeight: 900, fontSize: 40, color: W, letterSpacing: 2 }}>{b.text} {hh < 12 ? "AM" : "PM"}</span>
        {b.sub ? <span style={{ fontFamily: font, fontWeight: 700, fontSize: 30, color: style.accent, letterSpacing: 2 }}>{b.sub}</span> : null}
      </div>
    </AbsoluteFill>
  );
};

/** A one-year calendar ring for "exactly one year on the board". */
const Anniversary: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const dr = useDraw();
  const font = fontFamily(style.font);
  const A = style.accent;
  const C = 2 * Math.PI * 190;
  const p = dr(6, 40);
  return (
    <Card style={style} dur={dur} h={640}>
      <circle cx={300} cy={330} r={190} fill="none" stroke="rgba(255,255,255,0.15)" strokeWidth={26} />
      <circle cx={300} cy={330} r={190} fill="none" stroke={A} strokeWidth={26} strokeLinecap="round" strokeDasharray={C}
              strokeDashoffset={C * (1 - p)} transform="rotate(-90 300 330)" />
      {Array.from({ length: 12 }).map((_, i) => {
        const a = (i / 12) * Math.PI * 2 - Math.PI / 2;
        return <circle key={i} cx={300 + Math.cos(a) * 190} cy={330 + Math.sin(a) * 190} r={7} fill={W} opacity={p > i / 12 ? 1 : 0.25} />;
      })}
      <text x={300} y={320} textAnchor="middle" fontFamily={font} fontWeight={900} fontSize={120} fill={W}>1</text>
      <text x={300} y={380} textAnchor="middle" fontFamily={font} fontWeight={900} fontSize={40} fill={A}>YEAR</text>
      <Label x={540} y={270} p={dr(30, 10)} size={46} anchor="start" font={font}>{b.text}</Label>
      <Label x={540} y={340} p={dr(36, 10)} size={34} anchor="start" color={A} font={font}>{b.sub ?? ""}</Label>
      {(b.items ?? []).map((it, i) => (
        <Label key={i} x={540} y={410 + i * 50} p={dr(42 + i * 6, 10)} size={30} anchor="start" font={font}>{it}</Label>
      ))}
    </Card>
  );
};

/** Full-frame overlay with no card: a soft dark gradient from the top for legibility, then an SVG on the footage
 *  (the boxed cards were "too big/boxy"; he wants the pitch to show). */
const Bare: React.FC<{ dur: number; children: React.ReactNode }> = ({ dur, children }) => {
  const frame = useCurrentFrame();
  const fin = interpolate(frame, [0, 8], [0, 1], clamp);
  const exit = interpolate(frame, [dur - 8, dur], [1, 0], clamp);
  return (
    <AbsoluteFill style={{ opacity: exit }}>
      <AbsoluteFill style={{ opacity: fin, background: "linear-gradient(180deg, rgba(0,0,0,0.64) 0%, rgba(0,0,0,0.42) 40%, rgba(0,0,0,0) 64%)" }} />
      <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{ position: "absolute", inset: 0 }}>
        <defs>
          <filter id="sh" x="-20%" y="-40%" width="140%" height="180%">
            <feDropShadow dx="0" dy="4" stdDeviation="7" floodColor="#000" floodOpacity="0.85" />
          </filter>
        </defs>
        <g filter="url(#sh)">{children}</g>
      </svg>
    </AbsoluteFill>
  );
};

const SERVICE_ICONS = [
  "M-34 -22 L34 -22 L34 22 L-34 22 Z M0 -22 L0 22 M-34 -10 L-24 -10 L-24 10 L-34 10 M34 -10 L24 -10 L24 10 L34 10 M8 0 A8 8 0 1 1 -8 0 A8 8 0 1 1 8 0",
  "M26 0 A26 26 0 1 1 -26 0 A26 26 0 1 1 26 0 M0 -10 L10 -3 L6 9 L-6 9 L-10 -3 Z",
  "M-18 -26 L18 -26 L16 2 Q0 16 -16 2 Z M-18 -20 Q-34 -20 -29 -6 Q-25 2 -16 0 M18 -20 Q34 -20 29 -6 Q25 2 16 0 M0 10 L0 18 M-13 26 L13 26 L10 18 L-10 18 Z",
  "M-34 24 L0 -18 L34 24 Z M-11 24 L0 6 L11 24 M0 -18 L0 -32 L14 -27 L0 -22",
  "M-20 0 L20 0 M-20 -15 L-20 15 M-28 -10 L-28 10 M20 -15 L20 15 M28 -10 L28 10",
  "M-1 -16 A6 6 0 1 1 -13 -16 A6 6 0 1 1 -1 -16 M-8 -5 A6 6 0 1 1 -20 -5 A6 6 0 1 1 -8 -5 M5 -5 A6 6 0 1 1 -7 -5 A6 6 0 1 1 5 -5 M6 26 L34 -10",
];

/** A venue's services as a list straight on the footage: each line slides in with its icon drawing itself. "NAME|note". */
const Services: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const dr = useDraw();
  const font = fontFamily(style.font);
  const A = style.accent;
  const items = b.items ?? [];
  const at = (b.at ?? items.map((_, i) => 0.45 + i * 0.42)).map((x) => x * fps);
  return (
    <Bare dur={dur}>
      <text x={80} y={200 + (1 - dr(0, 10)) * 20} fontFamily={font} fontWeight={900} fontSize={40} letterSpacing={5} fill={A} opacity={dr(0, 10)}>{b.text}</text>
      <rect x={80} y={222} width={260 * dr(4, 16)} height={7} rx={3.5} fill={A} />
      {items.map((it, i) => {
        const p = interpolate(frame - at[i], [0, 10], [0, 1], { ...clamp, easing: Easing.out(Easing.back(1.4)) });
        const ip = interpolate(frame - at[i] - 3, [0, 18], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
        const [name, note] = it.split("|");
        const y = 320 + i * 118;
        return (
          <g key={i} opacity={Math.min(1, p * 1.4)} transform={`translate(${(1 - p) * -70} 0)`}>
            <g transform={`translate(126 ${y - 18})`}><Ink d={SERVICE_ICONS[i % SERVICE_ICONS.length]} p={ip} w={6} color={A} L={500} /></g>
            <text x={196} y={y} fontFamily={font} fontWeight={900} fontSize={58} fill={W}>{name}</text>
            {note ? <text x={198} y={y + 38} fontFamily={font} fontWeight={700} fontSize={28} letterSpacing={2} fill={A}>{note.toUpperCase()}</text> : null}
          </g>
        );
      })}
    </Bare>
  );
};

/** An event straight on the footage: a trophy draws itself, the name, a date pill, then the key facts line by line. */
const Event: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const dr = useDraw();
  const font = fontFamily(style.font);
  const A = style.accent;
  const items = b.items ?? [];
  const cup = "M-46 -72 L46 -72 L41 0 Q0 40 -41 0 Z M-46 -56 Q-86 -56 -74 -20 Q-66 0 -41 -4 M46 -56 Q86 -56 74 -20 Q66 0 41 -4 M0 26 L0 52 M-33 72 L33 72 L25 52 L-25 52 Z";
  return (
    <Bare dur={dur}>
      <g transform="translate(540 250)"><Ink d={cup} p={dr(2, 28)} w={8} color={A} L={1100} /></g>
      <text x={540} y={410 + (1 - dr(8, 10)) * 20} textAnchor="middle" fontFamily={font} fontWeight={900} fontSize={72} fill={W} opacity={dr(8, 10)}>{b.text}</text>
      <g opacity={dr(14, 10)}>
        <rect x={340} y={438} width={400} height={60} rx={30} fill={style.boxBg ?? A} stroke={style.boxBorder ?? "none"} strokeWidth={3} />
        <text x={540} y={480} textAnchor="middle" fontFamily={font} fontWeight={900} fontSize={34} fill={style.boxInk ?? style.ink}>{b.sub ?? ""}</text>
      </g>
      {items.map((it, i) => {
        const [big, small] = it.split("|");
        const p = dr(22 + i * 9, 12);
        const x = 210 + i * 330;
        return (
          <g key={i} opacity={p} transform={`translate(0 ${(1 - p) * 30})`}>
            <text x={x} y={600} textAnchor="middle" fontFamily={font} fontWeight={900} fontSize={i === 1 ? 58 : 50} fill={i === 1 ? A : W}>{big}</text>
            <text x={x} y={642} textAnchor="middle" fontFamily={font} fontWeight={700} fontSize={28} letterSpacing={1} fill="rgba(255,255,255,0.9)">{(small ?? "").toUpperCase()}</text>
          </g>
        );
      })}
    </Bare>
  );
};

/** Two offers compared straight on the footage: "a:" lines get a red cross, "b:" lines a gold tick. text = first heading, sub = second. */
const Compare: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const font = fontFamily(style.font);
  const A = style.accent;
  const R = "#E5484D";
  const items = b.items ?? [];
  const as = items.filter((x) => x.startsWith("a:")).map((x) => x.slice(2));
  const bs = items.filter((x) => x.startsWith("b:")).map((x) => x.slice(2));
  const at = (b.at ?? []).map((x) => x * fps);
  const p = (f: number, len = 10) => interpolate(frame - f, [0, len], [0, 1], { ...clamp, easing: Easing.out(Easing.back(1.3)) });
  const head = (t: string, y: number, f: number, col: string) => (
    <g opacity={Math.min(1, p(f) * 1.4)}>
      <text x={80} y={y + (1 - p(f)) * 20} fontFamily={font} fontWeight={900} fontSize={44} letterSpacing={5} fill={col}>{t}</text>
      <rect x={80} y={y + 22} width={240 * p(f + 3, 14)} height={7} rx={3.5} fill={col} />
    </g>
  );
  const line = (t: string, y: number, f: number, good: boolean, k: number) => {
    const q = p(f);
    const ink = interpolate(frame - f - 3, [0, 12], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
    const mark = good ? "M-16 0 L-4 12 L18 -14" : "M-14 -14 L14 14 M14 -14 L-14 14";
    return (
      <g key={k} opacity={Math.min(1, q * 1.4)} transform={`translate(${(1 - q) * -70} 0)`}>
        <g transform={`translate(112 ${y - 17})`}><Ink d={mark} p={ink} w={8} color={good ? A : R} L={80} /></g>
        <text x={160} y={y} fontFamily={font} fontWeight={900} fontSize={good ? 64 : 56} fill={good ? W : "rgba(255,255,255,0.78)"}>{t}</text>
      </g>
    );
  };
  const fa = at[0] ?? 0, fb = at[1] ?? 2.2 * fps;
  return (
    <Bare dur={dur}>
      {head(b.text, 190, fa, "rgba(255,255,255,0.85)")}
      {as.map((t, i) => line(t, 300 + i * 84, fa + 8 + i * 7, false, i))}
      {head(b.sub ?? "", 620, fb, A)}
      {bs.map((t, i) => line(t, 730 + i * 92, fb + 8 + i * 8, true, 10 + i))}
    </Bare>
  );
};

/** A light label straight on the footage, centred in the top space: small gold line (sub), big white line (text). */
const TopLabel: React.FC<{ b: DrawBeat; style: Style; dur: number }> = ({ b, style, dur }) => {
  const dr = useDraw();
  const font = fontFamily(style.font);
  const A = style.accent;
  const big = b.text.length > 18 ? 60 : 70;
  return (
    <Bare dur={dur}>
      {b.sub ? <text x={540} y={150 + (1 - dr(0, 9)) * 16} textAnchor="middle" fontFamily={font} fontWeight={900} fontSize={34} letterSpacing={5} fill={A} opacity={dr(0, 9)}>{b.sub}</text> : null}
      <text x={540} y={232 + (1 - dr(3, 10)) * 22} textAnchor="middle" fontFamily={font} fontWeight={900} fontSize={big} fill={W} opacity={dr(3, 10)}>{b.text}</text>
      <rect x={540 - 90 * dr(6, 14)} y={258} width={180 * dr(6, 14)} height={7} rx={3.5} fill={A} />
    </Bare>
  );
};

export const DrawView: React.FC<{ beat: DrawBeat; style: Style; dur: number }> = ({ beat: b, style, dur }) => {
  switch (b.kind) {
    case "chapter": return <Chapter b={b} style={style} dur={dur} />;
    case "zercher": return <Zercher style={style} dur={dur} />;
    case "lever": return <Lever b={b} style={style} dur={dur} />;
    case "body": return <Body b={b} style={style} dur={dur} />;
    case "modes": return <Modes b={b} style={style} dur={dur} />;
    case "adapt": return <Adapt b={b} style={style} dur={dur} />;
    case "functional": return <Functional b={b} style={style} dur={dur} />;
    case "tally": return <Tally b={b} style={style} dur={dur} />;
    case "plan": return <Plan b={b} style={style} dur={dur} />;
    case "clock": return <Clock b={b} style={style} dur={dur} />;
    case "anniversary": return <Anniversary b={b} style={style} dur={dur} />;
    case "services": return <Services b={b} style={style} dur={dur} />;
    case "event": return <Event b={b} style={style} dur={dur} />;
    case "label": return <TopLabel b={b} style={style} dur={dur} />;
    case "compare": return <Compare b={b} style={style} dur={dur} />;
    default: return null;
  }
};
