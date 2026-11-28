import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { COLORS, FONT, MONO, type Lang } from "./data";
import { Background } from "./Promo";
import { Radar } from "./Radar";
import { S } from "./strings";

export const README_FRAMES = 240;

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

export const ReadmeDemo: React.FC<{ lang: Lang }> = ({ lang }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const cmd = "wifiwho web";
  const n = Math.floor(interpolate(f, [6, 22], [0, cmd.length], clamp));
  const cursor = Math.floor(f / 8) % 2 === 0 ? "▍" : " ";
  const callout = spring({ frame: f - 130, fps, config: { damping: 12 } });
  const fadeOut = interpolate(f, [README_FRAMES - 12, README_FRAMES], [1, 0], clamp);
  const count = Math.round(interpolate(f, [30, 90], [0, 13], clamp));
  return (
    <AbsoluteFill style={{ opacity: fadeOut }}>
      <Background />
      <AbsoluteFill style={{ fontFamily: FONT, color: COLORS.text, flexDirection: "row", alignItems: "center", padding: "0 50px" }}>
        <div style={{ width: 560 }}>
          <div style={{ fontSize: 30, color: COLORS.muted, fontWeight: 700 }}>📡 {S[lang].name}</div>
          <div style={{ fontSize: 58, fontWeight: 900, lineHeight: 1.05, letterSpacing: -1.5, margin: "14px 0 30px" }}>{S[lang].q}</div>
          <div style={{ borderRadius: 20, background: "rgba(2,6,23,0.85)", border: "2px solid rgba(129,140,248,0.35)", padding: "22px 26px", fontFamily: MONO, fontSize: 30 }}>
            <span style={{ color: COLORS.known }}>$ </span>
            <span style={{ color: COLORS.cyan, fontWeight: 700 }}>{cmd.slice(0, n)}</span>
            {cursor}
          </div>
          <div style={{ display: "flex", gap: 14, marginTop: 30, fontSize: 26, fontWeight: 800 }}>
            <div style={{ padding: "10px 18px", borderRadius: 999, background: "rgba(255,255,255,0.07)" }}>
              {count} {S[lang].devices}
            </div>
            <div style={{ padding: "10px 18px", borderRadius: 999, background: "rgba(255,255,255,0.07)", color: COLORS.unknown }}>
              {Math.min(5, Math.round(count / 2.6))} {S[lang].unknown}
            </div>
            <div style={{ padding: "10px 18px", borderRadius: 999, background: "rgba(255,255,255,0.07)", color: COLORS.new }}>
              {f > 85 ? 1 : 0} {S[lang].new.toLowerCase()}
            </div>
          </div>
          <div
            style={{
              marginTop: 30,
              display: "inline-block",
              transform: `scale(${callout})`,
              transformOrigin: "left center",
              padding: "14px 24px",
              borderRadius: 18,
              background: COLORS.new,
              fontSize: 28,
              fontWeight: 900,
              color: "#fff",
            }}
          >
            {S[lang].stranger}
          </div>
        </div>
        <div style={{ marginLeft: 70 }}>
          <Radar lang={lang} size={580} start={28} stagger={4} focusNew={130} labelScale={1.45} />
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
