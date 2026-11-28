import React from "react";
import { AbsoluteFill, interpolate, Sequence, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { COLORS, DEVICES, FONT, MONO, type Lang, statusColor } from "./data";
import { Radar } from "./Radar";
import { REPO, S } from "./strings";

export const PROMO_FRAMES = 690;

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

// Fade + rise in at the start of a scene, fade out at its end.
const SceneFade: React.FC<{ dur: number; children: React.ReactNode }> = ({ dur, children }) => {
  const f = useCurrentFrame();
  const o = interpolate(f, [0, 8, dur - 8, dur], [0, 1, 1, 0], clamp);
  const y = interpolate(f, [0, 10], [40, 0], clamp);
  return <AbsoluteFill style={{ opacity: o, transform: `translateY(${y}px)` }}>{children}</AbsoluteFill>;
};

export const Background: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: `radial-gradient(120% 80% at 50% 0%, ${COLORS.bg2} 0%, ${COLORS.bg1} 60%)` }}>
      <AbsoluteFill
        style={{
          backgroundImage: "linear-gradient(rgba(129,140,248,0.07) 2px, transparent 2px), linear-gradient(90deg, rgba(129,140,248,0.07) 2px, transparent 2px)",
          backgroundSize: "90px 90px",
          backgroundPosition: `0 ${(f * 1.5) % 90}px`,
        }}
      />
    </AbsoluteFill>
  );
};

const Pop: React.FC<{ delay?: number; children: React.ReactNode; style?: React.CSSProperties }> = ({ delay = 0, children, style }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const s = spring({ frame: f - delay, fps, config: { damping: 10, mass: 0.6 } });
  return <div style={{ transform: `scale(${s})`, opacity: Math.min(1, s * 1.5), ...style }}>{children}</div>;
};

const Hook: React.FC<{ lang: Lang }> = ({ lang }) => {
  const f = useCurrentFrame();
  const shake = f > 30 && f < 50 ? Math.sin(f * 2.2) * 10 : 0;
  const spin = f * 12;
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", fontFamily: FONT, color: COLORS.text }}>
      <div style={{ position: "relative", width: 260, height: 260, marginBottom: 70 }}>
        <svg width={260} height={260} style={{ position: "absolute", transform: `rotate(${spin}deg)` }}>
          <circle cx={130} cy={130} r={110} fill="none" stroke={COLORS.accent} strokeOpacity={0.25} strokeWidth={14} />
          <circle cx={130} cy={130} r={110} fill="none" stroke={COLORS.cyan} strokeWidth={14} strokeDasharray="160 600" strokeLinecap="round" />
        </svg>
        <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 120 }}>📶</div>
      </div>
      <Pop delay={4}>
        <div style={{ fontSize: 150, fontWeight: 900, letterSpacing: -4, transform: `translateX(${shake}px)` }}>{S[lang].hook1}</div>
      </Pop>
      <Pop delay={16}>
        <div style={{ fontSize: 150, fontWeight: 900, letterSpacing: -4, color: COLORS.new }}>{S[lang].hook2} 😤</div>
      </Pop>
    </AbsoluteFill>
  );
};

const Question: React.FC<{ lang: Lang }> = ({ lang }) => {
  const f = useCurrentFrame();
  const marks = Array.from({ length: 9 });
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", fontFamily: FONT, color: COLORS.text }}>
      {marks.map((_, i) => {
        const a = (i / marks.length) * Math.PI * 2 + f * 0.02;
        const r = 380 + Math.sin(f * 0.1 + i) * 30;
        return (
          <Pop key={i} delay={i * 3} style={{ position: "absolute", left: 540 + Math.cos(a) * r - 40, top: 960 + Math.sin(a) * r * 1.3 - 60 }}>
            <div style={{ fontSize: 90, fontWeight: 900, color: i % 3 === 0 ? COLORS.new : COLORS.unknown }}>?</div>
          </Pop>
        );
      })}
      <Pop delay={6}>
        <div style={{ fontSize: 112, fontWeight: 900, textAlign: "center", lineHeight: 1.05, padding: "0 90px", letterSpacing: -3 }}>{S[lang].q}</div>
      </Pop>
    </AbsoluteFill>
  );
};

const Terminal: React.FC<{ lang: Lang }> = ({ lang }) => {
  const f = useCurrentFrame();
  const l1 = "pipx install git+…/whos-on-my-wifi";
  const l2 = "wifiwho web";
  const n1 = Math.floor(interpolate(f, [4, 26], [0, l1.length], clamp));
  const n2 = Math.floor(interpolate(f, [34, 46], [0, l2.length], clamp));
  const cursor = Math.floor(f / 8) % 2 === 0 ? "▍" : " ";
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", fontFamily: FONT, color: COLORS.text }}>
      <Pop>
        <div style={{ fontSize: 96, fontWeight: 900, marginBottom: 70, letterSpacing: -2 }}>{S[lang].install}</div>
      </Pop>
      <div style={{ width: 960, borderRadius: 36, background: "rgba(2,6,23,0.85)", border: "2px solid rgba(129,140,248,0.35)", boxShadow: "0 40px 120px rgba(0,0,0,0.5)", overflow: "hidden" }}>
        <div style={{ display: "flex", gap: 16, padding: "26px 30px", background: "rgba(255,255,255,0.04)" }}>
          {["#ef4444", "#eab308", "#22c55e"].map((c) => (
            <div key={c} style={{ width: 26, height: 26, borderRadius: 13, background: c }} />
          ))}
        </div>
        <div style={{ fontFamily: MONO, fontSize: 38, padding: "40px 40px 54px", lineHeight: 1.7, whiteSpace: "nowrap" }}>
          <div>
            <span style={{ color: COLORS.known }}>$ </span>
            {l1.slice(0, n1)}
            {f < 30 ? cursor : ""}
          </div>
          {f >= 28 && (
            <div>
              <span style={{ color: COLORS.known }}>$ </span>
              <span style={{ color: COLORS.cyan, fontWeight: 700 }}>{l2.slice(0, n2)}</span>
              {cursor}
            </div>
          )}
        </div>
      </div>
    </AbsoluteFill>
  );
};

const Count: React.FC<{ to: number; from: number; dur?: number }> = ({ to, from, dur = 30 }) => {
  const f = useCurrentFrame();
  return <>{Math.round(interpolate(f, [from, from + dur], [0, to], clamp))}</>;
};

const Chip: React.FC<{ color: string; children: React.ReactNode }> = ({ color, children }) => (
  <div style={{ padding: "18px 30px", borderRadius: 999, background: "rgba(255,255,255,0.07)", border: `2px solid ${color}55`, fontSize: 44, fontWeight: 800, color }}>{children}</div>
);

const MapScene: React.FC<{ lang: Lang }> = ({ lang }) => {
  const f = useCurrentFrame();
  const focus = 105;
  const callout = spring({ frame: f - focus - 6, fps: 30, config: { damping: 12 } });
  return (
    <AbsoluteFill style={{ fontFamily: FONT, color: COLORS.text, alignItems: "center" }}>
      <div style={{ display: "flex", gap: 22, marginTop: 190, flexWrap: "wrap", justifyContent: "center", padding: "0 40px" }}>
        <Chip color={COLORS.text}>
          <Count to={13} from={10} /> {S[lang].devices}
        </Chip>
        <Chip color={COLORS.unknown}>
          <Count to={5} from={20} /> {S[lang].unknown}
        </Chip>
        <Chip color={COLORS.new}>
          <Count to={1} from={60} dur={6} /> {S[lang].new.toLowerCase()}
        </Chip>
      </div>
      <div style={{ position: "absolute", top: 440 }}>
        <Radar lang={lang} size={940} start={14} stagger={5} focusNew={focus} labelScale={1.35} />
      </div>
      <div
        style={{
          position: "absolute",
          bottom: 230,
          transform: `scale(${callout})`,
          padding: "30px 50px",
          borderRadius: 32,
          background: COLORS.new,
          fontSize: 54,
          fontWeight: 900,
          color: "#fff",
          boxShadow: "0 20px 80px rgba(244,63,94,0.5)",
        }}
      >
        {S[lang].stranger}
      </div>
    </AbsoluteFill>
  );
};

const HogScene: React.FC<{ lang: Lang }> = ({ lang }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const top = [...DEVICES].sort((a, b) => b.mbps - a.mbps).slice(0, 5);
  const max = top[0].mbps;
  return (
    <AbsoluteFill style={{ fontFamily: FONT, color: COLORS.text, padding: "0 80px", justifyContent: "center" }}>
      <Pop>
        <div style={{ fontSize: 92, fontWeight: 900, lineHeight: 1.05, letterSpacing: -2, marginBottom: 24 }}>{S[lang].hog}</div>
      </Pop>
      <div style={{ fontSize: 40, color: COLORS.muted, marginBottom: 70 }}>{S[lang].hogSub}</div>
      {top.map((d, i) => {
        const s = spring({ frame: f - 10 - i * 5, fps, config: { damping: 14 } });
        const w = (d.mbps / max) * 640 * s;
        const col = statusColor(d.status);
        return (
          <div key={i} style={{ display: "flex", alignItems: "center", marginBottom: 46, opacity: Math.min(1, s * 2) }}>
            <div style={{ fontSize: 70, width: 100 }}>{i === 0 ? "🏆" : d.icon}</div>
            <div style={{ flex: 1 }}>
              <div style={{ fontSize: 46, fontWeight: 800, color: d.status === "known" ? COLORS.text : col, marginBottom: 12 }}>
                {d.name[lang]}
                {d.status === "new" ? `  🚨 ${S[lang].new}` : ""}
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 24 }}>
                <div style={{ width: w, height: 40, borderRadius: 20, background: i === 0 ? `linear-gradient(90deg, ${COLORS.new}, #fb923c)` : `linear-gradient(90deg, ${COLORS.accent}, ${COLORS.cyan})` }} />
                <div style={{ fontSize: 42, fontWeight: 800, fontFamily: MONO }}>{(d.mbps * s).toFixed(1)} Mbps</div>
              </div>
            </div>
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

const GradeScene: React.FC<{ lang: Lang }> = ({ lang }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const slam = spring({ frame: f - 12, fps, config: { damping: 8, mass: 1.2 } });
  const scale = interpolate(slam, [0, 1], [3, 1]);
  return (
    <AbsoluteFill style={{ fontFamily: FONT, color: COLORS.text, alignItems: "center", justifyContent: "center" }}>
      <Pop>
        <div style={{ fontSize: 76, fontWeight: 900, letterSpacing: -2, marginBottom: 60 }}>🏅 {S[lang].grade}</div>
      </Pop>
      <div
        style={{
          width: 440,
          height: 440,
          borderRadius: 220,
          border: `18px solid ${COLORS.new}`,
          background: "rgba(244,63,94,0.15)",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          fontSize: 300,
          fontWeight: 900,
          color: COLORS.new,
          transform: `scale(${scale}) rotate(${(1 - slam) * -20}deg)`,
          opacity: Math.min(1, slam * 2),
          boxShadow: "0 0 160px rgba(244,63,94,0.45)",
        }}
      >
        F
      </div>
      <Pop delay={24}>
        <div style={{ fontSize: 66, fontWeight: 900, color: COLORS.new, marginTop: 70, textAlign: "center", padding: "0 60px" }}>{S[lang].verdict}</div>
      </Pop>
      <Pop delay={36}>
        <div style={{ fontSize: 42, color: COLORS.muted, marginTop: 30 }}>{S[lang].share}</div>
      </Pop>
    </AbsoluteFill>
  );
};

const CtaScene: React.FC<{ lang: Lang }> = ({ lang }) => {
  const f = useCurrentFrame();
  const glow = 0.5 + 0.5 * Math.sin(f * 0.2);
  return (
    <AbsoluteFill style={{ fontFamily: FONT, color: COLORS.text, alignItems: "center", justifyContent: "center", textAlign: "center" }}>
      <div style={{ position: "absolute", top: 120, opacity: 0.35 }}>
        <Radar lang={lang} size={840} start={-200} showPackets labelScale={0.001} />
      </div>
      <Pop>
        <div style={{ fontSize: 150, marginBottom: 10 }}>📡</div>
      </Pop>
      <Pop delay={4}>
        <div style={{ fontSize: 118, fontWeight: 900, letterSpacing: -4, lineHeight: 1, textShadow: `0 0 ${40 * glow}px rgba(129,140,248,0.8)` }}>{S[lang].name}</div>
      </Pop>
      <div style={{ marginTop: 60, display: "flex", flexDirection: "column", gap: 22, fontSize: 50, fontWeight: 700 }}>
        <Pop delay={12}>✅ {S[lang].cta1}</Pop>
        <Pop delay={17}>🌏 {S[lang].cta2}</Pop>
        <Pop delay={22}>🏠 {S[lang].cta3}</Pop>
      </div>
      <Pop delay={30}>
        <div style={{ marginTop: 80, padding: "30px 46px", borderRadius: 28, background: "rgba(2,6,23,0.85)", border: "2px solid rgba(129,140,248,0.5)", fontFamily: MONO, fontSize: 36, color: COLORS.cyan }}>{REPO}</div>
      </Pop>
      <Pop delay={38}>
        <div style={{ marginTop: 50, fontSize: 60, fontWeight: 900, color: COLORS.unknown }}>{S[lang].star}</div>
      </Pop>
    </AbsoluteFill>
  );
};

const scenes: [number, number, React.FC<{ lang: Lang }>][] = [
  [0, 75, Hook],
  [75, 75, Question],
  [150, 75, Terminal],
  [225, 195, MapScene],
  [420, 90, HogScene],
  [510, 80, GradeScene],
  [590, 100, CtaScene],
];

export const Promo: React.FC<{ lang: Lang }> = ({ lang }) => {
  return (
    <AbsoluteFill>
      <Background />
      {scenes.map(([from, dur, Comp], i) => (
        <Sequence key={i} from={from} durationInFrames={dur}>
          <SceneFade dur={i === scenes.length - 1 ? dur + 20 : dur}>
            <Comp lang={lang} />
          </SceneFade>
        </Sequence>
      ))}
      <AbsoluteFill style={{ justifyContent: "flex-end", alignItems: "center", paddingBottom: 60, fontFamily: FONT, fontSize: 28, color: "rgba(148,163,184,0.7)" }}>
        {S[lang].demo}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
