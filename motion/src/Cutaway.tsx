/**
 * Coded cutaways: full-screen animations that replace a shot's picture while the speaker's voice carries on
 *  (any part where he is smoking becomes motion graphics). Rendered silent, then spliced into
 * cut.mp4 by tbncut/cutaway.py, so the captions and graphics still go on top.
 * Everything sits between y 560 and y 1450: the hook lives above it, the captions below.
 */
import React from "react";
import { AbsoluteFill, CalculateMetadataFunction, Composition, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { fontFamily } from "./fonts";

export type CutawayProps = { variant: "jobs" | "checklist"; seconds: number; fps: number };

const GREEN = "#41B06E", MINT = "#8DECB4", INK = "#141E46", PANEL = "#1D2A5C", LINE = "#2E3C78", CREAM = "#FFF5E0"; // TBN colours (Operating Playbook §1)
const clamp = { extrapolateLeft: "clamp" as const, extrapolateRight: "clamp" as const };
const font = fontFamily("Poppins");

const useSpring = (delay: number, damping = 14) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({ frame: frame - delay * fps, fps, config: { damping, stiffness: 140, mass: 0.8 } });
};

const Backdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  return (
    <AbsoluteFill style={{ background: INK, overflow: "hidden" }}>
      <AbsoluteFill style={{
        backgroundImage: `linear-gradient(${LINE} 2px, transparent 2px), linear-gradient(90deg, ${LINE} 2px, transparent 2px)`,
        backgroundSize: "90px 90px", backgroundPosition: `0 ${t * 40}px`, opacity: 0.5,
      }} />
      <div style={{
        position: "absolute", left: 540 - 620 + Math.sin(t * 1.3) * 90, top: 1000 - 620 + Math.cos(t) * 70, width: 1240, height: 1240, borderRadius: "50%",
        background: `radial-gradient(circle, ${GREEN}55 0%, ${GREEN}12 45%, transparent 70%)`,
      }} />
      {Array.from({ length: 16 }, (_, k) => {
        const x = (k * 367) % 1080, speed = 50 + (k * 37) % 90;
        const y = 1950 - ((t * speed + k * 211) % 2000);
        return <div key={k} style={{ position: "absolute", left: x, top: y, width: 8 + k % 3 * 5, height: 8 + k % 3 * 5, borderRadius: 3, background: GREEN, opacity: 0.16 + (k % 4) * 0.08, transform: `rotate(${t * 60 + k * 30}deg)` }} />;
      })}
    </AbsoluteFill>
  );
};

const Check: React.FC<{ at: number; size?: number }> = ({ at, size = 58 }) => {
  const pop = useSpring(at, 10);
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const draw = interpolate(frame, [(at + 0.08) * fps, (at + 0.32) * fps], [30, 0], clamp);
  return (
    <div style={{ width: size, height: size, borderRadius: "50%", background: GREEN, transform: `scale(${pop})`, display: "grid", placeItems: "center", flex: "none" }}>
      <svg width={size * 0.62} height={size * 0.62} viewBox="0 0 24 24" fill="none" stroke={CREAM} strokeWidth={4} strokeLinecap="round" strokeLinejoin="round">
        <path d="M4 13l5 5L20 7" strokeDasharray={30} strokeDashoffset={draw} />
      </svg>
    </div>
  );
};

const JOBS = [
  { name: "Cleaner", place: "House, today" },
  { name: "Electrician", place: "Fix the wiring" },
  { name: "Mechanic", place: "Car repair" },
];

const JobCard: React.FC<{ job: (typeof JOBS)[number]; at: number; picked?: number }> = ({ job, at, picked }) => {
  const s = useSpring(at);
  const on = useSpring(picked ?? 99, 12);
  return (
    <div style={{
      display: "flex", alignItems: "center", gap: 22, padding: "42px 24px", borderRadius: 24, background: PANEL, border: `3px solid ${on > 0.5 ? GREEN : LINE}`,
      opacity: s, transform: `translateX(${(1 - s) * 340}px) scale(${1 + on * 0.04})`,
    }}>
      <div style={{ width: 66, height: 66, borderRadius: 18, background: `${GREEN}26`, color: GREEN, fontWeight: 900, fontSize: 36, display: "grid", placeItems: "center" }}>{job.name[0]}</div>
      <div style={{ flex: 1 }}>
        <div style={{ color: CREAM, fontSize: 34, fontWeight: 800, lineHeight: 1.1 }}>{job.name}</div>
        <div style={{ color: MINT, fontSize: 24, fontWeight: 600 }}>{job.place}</div>
      </div>
      {picked !== undefined ? <Check at={picked + 0.1} /> : null}
    </div>
  );
};

/** "You just go there and look at the job available": a phone fills with jobs and one gets taken. */
const Jobs: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const rise = useSpring(0, 13);
  const tilt = Math.sin(frame / fps * 1.4) * 1.6;
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: 540 - 300, top: 590, width: 600, height: 850, transform: `translateY(${(1 - rise) * 1000}px) rotate(${tilt}deg)` }}>
        <div style={{ position: "absolute", inset: 0, borderRadius: 64, background: "#0E1533", border: `8px solid ${LINE}`, boxShadow: `0 40px 120px ${GREEN}44`, padding: "34px 26px", display: "flex", flexDirection: "column", gap: 20, fontFamily: font }}>
          <div style={{ alignSelf: "center", width: 150, height: 26, borderRadius: 13, background: LINE }} />
          <div style={{ color: CREAM, fontSize: 44, fontWeight: 900, marginTop: 8 }}>Work<span style={{ color: GREEN }}>Tick</span></div>
          <div style={{ color: MINT, fontSize: 26, fontWeight: 600, marginTop: -14 }}>Jobs available</div>
          <JobCard job={JOBS[0]} at={0.55} />
          <JobCard job={JOBS[1]} at={0.95} picked={2.5} />
          <JobCard job={JOBS[2]} at={1.35} />
        </div>
      </div>
    </AbsoluteFill>
  );
};

const House: React.FC<{ at: number }> = ({ at }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const draw = interpolate(frame, [at * fps, (at + 1) * fps], [1, 0], { ...clamp, easing: Easing.out(Easing.cubic) });
  return (
    <svg width={330} height={310} viewBox="0 0 120 112" fill="none" stroke={GREEN} strokeWidth={5} strokeLinecap="round" strokeLinejoin="round">
      <path pathLength={1} strokeDasharray={1} strokeDashoffset={draw} d="M8 54 60 8l52 46M22 44v60h76V44" />
      <path pathLength={1} strokeDasharray={1} strokeDashoffset={draw} d="M48 104V70h24v34" />
    </svg>
  );
};

const TASKS = ["Arrange the table", "Clean the fridge", "Mop the floor"];

/** "Doesn't know what to do, except I tell the person": a question mark over the house, then the list arrives. */
const Checklist: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const q = useSpring(1.2, 9);
  const qOut = interpolate(t, [3.7, 4.05], [1, 0], clamp);
  const lift = useSpring(3.7, 15);
  const card = useSpring(3.8, 14);
  return (
    <AbsoluteFill style={{ fontFamily: font }}>
      <div style={{ position: "absolute", left: 0, right: 0, top: 690 - lift * 110, display: "grid", placeItems: "center", transform: `scale(${1.25 - lift * 0.55})` }}>
        <House at={0.1} />
      </div>
      <div style={{ position: "absolute", left: 0, right: 0, top: 480, textAlign: "center", color: CREAM, fontSize: 200, fontWeight: 900, opacity: qOut, transform: `scale(${q * qOut}) rotate(${Math.sin(t * 5) * 7}deg)` }}>?</div>
      <div style={{
        position: "absolute", left: 90, right: 90, top: 880, padding: "36px 40px", borderRadius: 34, background: PANEL, border: `3px solid ${LINE}`, boxShadow: `0 30px 100px ${GREEN}44`,
        display: "flex", flexDirection: "column", gap: 26, opacity: card, transform: `translateY(${(1 - card) * 500}px) rotate(${(1 - card) * -5}deg)`,
      }}>
        <div style={{ color: GREEN, fontSize: 32, fontWeight: 800, letterSpacing: 2 }}>TODAY'S LIST</div>
        {TASKS.map((task, k) => {
          const at = 4.3 + k * 0.55;
          const line = interpolate(t, [at, at + 0.3], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
          return (
            <div key={task} style={{ display: "flex", alignItems: "center", gap: 24, opacity: line, transform: `translateX(${(1 - line) * 60}px)` }}>
              <Check at={at + 0.2} />
              <div style={{ color: CREAM, fontSize: 46, fontWeight: 800 }}>{task}</div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

const Cutaway: React.FC<CutawayProps> = ({ variant }) => (
  <AbsoluteFill style={{ fontFamily: font }}>
    <Backdrop />
    {variant === "jobs" ? <Jobs /> : <Checklist />}
  </AbsoluteFill>
);

const calculateMetadata: CalculateMetadataFunction<CutawayProps> = ({ props }) => ({
  durationInFrames: Math.max(1, Math.round(props.seconds * props.fps)),
  fps: props.fps,
});

export const CutawayComposition: React.FC = () => (
  <Composition id="Cutaway" component={Cutaway} durationInFrames={120} fps={30} width={1080} height={1920}
    defaultProps={{ variant: "jobs", seconds: 4, fps: 30 } as CutawayProps} calculateMetadata={calculateMetadata} />
);
