import React from "react";
import { Audio } from "@remotion/media";
import { AbsoluteFill, Easing, Img, interpolate, Sequence, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { fontFamily } from "./fonts";
import { Rings } from "./Motion";

/** Brand colours (The Boost Nation). */
const C = { green: "#41B06E", mint: "#8DECB4", navy: "#141E46", cream: "#FFF5E0" };

export type Chapter = { s: number; e: number; text: string; kicker?: string };
export type EndCard = { s: number; logo: string; line: string; url: string; cta: string };

/** Deep navy extrusion under green type: reads on a pale sunset sky and on a blue one. */
const extrude = (depth: number) =>
  [...Array(depth)].map((_, i) => `${i + 1}px ${i + 1}px 0 ${C.navy}`).join(", ") + `, ${depth + 8}px ${depth + 14}px 34px rgba(0,0,0,0.35)`;

/** Font size that makes the longest line fill ~92% of the width (Poppins Black caps run ~0.7em a letter). */
const fit = (lines: string[], width: number, max: number) =>
  Math.min(max, (width * 0.92) / (Math.max(...lines.map((l) => l.length)) * 0.7));

/** One giant word block: letters spring up out of a mask one after another, drift while it holds, lift away at the end. */
const BigWord: React.FC<{ text: string; dur: number; top: number }> = ({ text, dur, top }) => {
  const frame = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const lines = text.split("\n");
  const size = fit(lines, width, 330);
  const exit = interpolate(frame, [dur - 9, dur], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.in(Easing.cubic) });
  const drift = interpolate(frame, [0, dur], [1, 1.06]);
  let k = 0;
  return (
    <div style={{ position: "absolute", left: 0, right: 0, top, display: "flex", flexDirection: "column", alignItems: "center",
                  transform: `translateY(${-60 * exit}px) scale(${drift})`, opacity: 1 - exit, transformOrigin: "50% 30%" }}>
      {lines.map((line, li) => (
        <div key={li} style={{ display: "flex", overflow: "hidden", padding: "0 30px 26px", marginTop: li ? -size * 0.2 : 0 }}>
          {line.split("").map((ch, i) => {
            const d = (k++) * 1.6;
            const p = spring({ frame: frame - d, fps, config: { damping: 14, stiffness: 170, mass: 0.8 } });
            return (
              <span key={i} style={{ display: "inline-block", fontFamily: fontFamily("Poppins"), fontWeight: 900, fontSize: size,
                                     lineHeight: 1, letterSpacing: -size * 0.03, color: C.green, textShadow: extrude(Math.round(size / 30)),
                                     transform: `translateY(${interpolate(p, [0, 1], [110, 0])}%) rotate(${interpolate(p, [0, 1], [8, 0])}deg)`,
                                     whiteSpace: "pre" }}>
                {ch}
              </span>
            );
          })}
        </div>
      ))}
    </div>
  );
};

/** Chapter tag up in the sky: a navy pill that slides in, mint type, a line that draws out from it. */
const Kicker: React.FC<{ text: string; dur: number; top: number }> = ({ text, dur, top }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = spring({ frame: frame - 4, fps, config: { damping: 16, stiffness: 160 } });
  const line = interpolate(frame, [8, 26], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  const exit = interpolate(frame, [dur - 8, dur], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <div style={{ position: "absolute", top, left: 0, right: 0, display: "flex", justifyContent: "center", alignItems: "center", gap: 18, opacity: exit }}>
      <div style={{ height: 4, width: 120 * line, background: C.mint, borderRadius: 2 }} />
      <div style={{ background: C.navy, color: C.mint, fontFamily: fontFamily("Poppins"), fontWeight: 800, fontSize: 34, letterSpacing: 6,
                    padding: "12px 28px", borderRadius: 40, border: `3px solid ${C.green}`,
                    transform: `translateY(${interpolate(p, [0, 1], [-40, 0])}px) scale(${interpolate(p, [0, 1], [0.8, 1])})`, opacity: p }}>
        {text}
      </div>
      <div style={{ height: 4, width: 120 * line, background: C.mint, borderRadius: 2 }} />
    </div>
  );
};

/** All the chapter graphics: drawn between the footage and the speaker cutout, so they sit behind her. */
export const Chapters: React.FC<{ chapters: Chapter[] }> = ({ chapters }) => {
  const { fps, height } = useVideoConfig();
  return (
    <>
      {chapters.map((c, i) => {
        const from = Math.round(c.s * fps);
        const dur = Math.max(12, Math.round((c.e - c.s) * fps));
        return (
          <Sequence key={i} name={`chapter: ${c.text}`} from={from} durationInFrames={dur} premountFor={fps}>
            <AbsoluteFill>
              {c.kicker ? <Kicker text={c.kicker} dur={dur} top={height * 0.075} /> : null}
              <BigWord text={c.text} dur={dur} top={height * 0.13} />
            </AbsoluteFill>
            <Audio src={staticFile(i === 0 || /BOOST/.test(c.text) ? "sfx/impact.wav" : "sfx/whoosh.wav")} volume={0.45} />
          </Sequence>
        );
      })}
    </>
  );
};

/** Animated end card: navy wipe, logo springs in over a ring burst, the line staggers in, the URL types on, the button pulses. */
export const EndCardView: React.FC<{ card: EndCard }> = ({ card }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const wipe = interpolate(frame, [0, 14], [0, 1], { extrapolateRight: "clamp", easing: Easing.inOut(Easing.cubic) });
  const logo = spring({ frame: frame - 8, fps, config: { damping: 11, stiffness: 120, mass: 0.9 } });
  const glow = interpolate(Math.sin(frame / 9), [-1, 1], [0.25, 0.45]);
  const typed = Math.floor(interpolate(frame, [34, 34 + card.url.length * 1.4], [0, card.url.length], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }));
  const under = interpolate(frame, [34 + card.url.length * 1.4, 34 + card.url.length * 1.4 + 12], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  const btn = spring({ frame: frame - 62, fps, config: { damping: 12, stiffness: 160 } });
  const pulse = 1 + 0.04 * Math.max(0, Math.sin((frame - 62) / 6));
  const words = card.line.split(" ");
  return (
    <AbsoluteFill style={{ clipPath: `circle(${wipe * 120}% at 50% 35%)`, background: `radial-gradient(circle at 50% 36%, #1f2d63 0%, ${C.navy} 62%)` }}>
      {/* soft green light behind the logo, breathing */}
      <div style={{ position: "absolute", left: width / 2 - 420, top: height * 0.36 - 420, width: 840, height: 840, borderRadius: "50%",
                    background: `radial-gradient(circle, rgba(65,176,110,${glow}) 0%, rgba(65,176,110,0) 65%)` }} />
      <Sequence from={10} durationInFrames={50}><AbsoluteFill style={{ transform: `translateY(${height * 0.36 - height / 2}px)` }}><Rings color={C.green} /></AbsoluteFill></Sequence>
      <Img src={staticFile(card.logo)} style={{ position: "absolute", width: 420, left: width / 2 - 210, top: height * 0.36 - 210,
                                                 transform: `scale(${logo}) rotate(${interpolate(logo, [0, 1], [-12, 0])}deg)` }} />
      <div style={{ position: "absolute", top: height * 0.56, left: 0, right: 0, display: "flex", justifyContent: "center", gap: 22 }}>
        {words.map((w, i) => {
          const p = spring({ frame: frame - 22 - i * 4, fps, config: { damping: 14, stiffness: 180 } });
          return (
            <span key={i} style={{ fontFamily: fontFamily("Poppins"), fontWeight: 900, fontSize: 68, color: C.cream, letterSpacing: 1,
                                   opacity: p, transform: `translateY(${interpolate(p, [0, 1], [40, 0])}px)` }}>{w}</span>
          );
        })}
      </div>
      <div style={{ position: "absolute", top: height * 0.63, left: 0, right: 0, textAlign: "center" }}>
        <span style={{ fontFamily: fontFamily("Poppins"), fontWeight: 800, fontSize: 80, color: C.green, position: "relative" }}>
          {card.url.slice(0, typed)}
          <span style={{ opacity: typed < card.url.length && frame % 16 < 8 ? 1 : 0, color: C.mint }}>|</span>
          <div style={{ position: "absolute", left: 0, bottom: -10, height: 8, borderRadius: 4, width: `${under * 100}%`, background: C.mint }} />
        </span>
      </div>
      <div style={{ position: "absolute", top: height * 0.72, left: 0, right: 0, display: "flex", justifyContent: "center" }}>
        <div style={{ fontFamily: fontFamily("Poppins"), fontWeight: 800, fontSize: 46, letterSpacing: 4, color: C.navy, background: C.mint,
                      padding: "22px 60px", borderRadius: 60, opacity: btn, transform: `scale(${btn * pulse})`,
                      boxShadow: `0 0 ${40 * btn}px rgba(141,236,180,0.55)` }}>
          {card.cta}
        </div>
      </div>
      <Audio src={staticFile("sfx/whoosh.wav")} volume={0.5} />
      <Sequence from={8}><Audio src={staticFile("sfx/impact.wav")} volume={0.55} /></Sequence>
      <Sequence from={62}><Audio src={staticFile("sfx/pop.wav")} volume={0.5} /></Sequence>
    </AbsoluteFill>
  );
};
