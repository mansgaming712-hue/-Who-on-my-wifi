import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { COLORS, DEVICES, FONT, ROUTER, type Lang, statusColor } from "./data";
import { S } from "./strings";

type Props = {
  lang: Lang;
  size: number; // square side in px
  start?: number; // frame when devices start popping in
  stagger?: number;
  showPackets?: boolean;
  focusNew?: number; // frame from which the NEW device gets extra emphasis
  labelScale?: number;
};

export const Radar: React.FC<Props> = ({ lang, size, start = 0, stagger = 5, showPackets = true, focusNew, labelScale = 1 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const c = size / 2;
  const r1 = size * 0.33;
  const r2 = size * 0.46;
  const node = size * 0.05;
  const sweep = (frame * 3) % 360;

  const pos = DEVICES.map((d, i) => {
    const a = ((-90 + (i * 360) / DEVICES.length) * Math.PI) / 180;
    const r = i % 2 === 0 ? r2 : r1;
    return { x: c + Math.cos(a) * r, y: c + Math.sin(a) * r };
  });

  const routerIn = spring({ frame: frame - (start - 8), fps, config: { damping: 12 } });

  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} style={{ overflow: "visible", fontFamily: FONT }}>
      <defs>
        <radialGradient id="glow" cx="50%" cy="50%" r="50%">
          <stop offset="0" stopColor={COLORS.accent} stopOpacity="0.35" />
          <stop offset="1" stopColor={COLORS.accent} stopOpacity="0" />
        </radialGradient>
        <linearGradient id="sweep" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor={COLORS.cyan} stopOpacity="0" />
          <stop offset="1" stopColor={COLORS.cyan} stopOpacity="0.28" />
        </linearGradient>
      </defs>

      {[r1, r2, size * 0.53].map((r, i) => (
        <circle key={i} cx={c} cy={c} r={r} fill="none" stroke={COLORS.accent} strokeOpacity={0.14} strokeWidth={2} />
      ))}
      <g transform={`rotate(${sweep} ${c} ${c})`}>
        <path d={`M ${c} ${c} L ${c + size * 0.48} ${c} A ${size * 0.48} ${size * 0.48} 0 0 0 ${c + size * 0.48 * Math.cos(-0.6)} ${c + size * 0.48 * Math.sin(-0.6)} Z`} fill="url(#sweep)" />
      </g>

      {DEVICES.map((d, i) => {
        const t = start + i * stagger;
        const s = spring({ frame: frame - t, fps, config: { damping: 11, mass: 0.7 } });
        if (s <= 0.001) return null;
        const p = pos[i];
        const x = c + (p.x - c) * s;
        const y = c + (p.y - c) * s;
        const col = statusColor(d.status);
        const isNew = d.status === "new";
        const emph = focusNew !== undefined && isNew ? interpolate(frame, [focusNew, focusNew + 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) : 0;
        const dim = focusNew !== undefined && !isNew ? interpolate(frame, [focusNew, focusNew + 10], [1, 0.35], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) : 1;
        const packets = showPackets && d.mbps > 0 ? Math.min(4, 1 + Math.floor(d.mbps / 6)) : 0;
        const speed = 0.012 + d.mbps * 0.0012;
        return (
          <g key={i} opacity={dim}>
            <line x1={c} y1={c} x2={x} y2={y} stroke={isNew ? COLORS.new : COLORS.accent} strokeOpacity={isNew ? 0.7 : 0.25} strokeWidth={isNew ? 4 : 2} />
            {Array.from({ length: packets }).map((_, k) => {
              const ph = (frame * speed + k / packets + i * 0.13) % 1;
              return <circle key={k} cx={x + (c - x) * ph} cy={y + (c - y) * ph} r={size * 0.006} fill={isNew ? COLORS.new : COLORS.cyan} />;
            })}
            {d.status !== "known" &&
              [0, 1].map((k) => {
                const ph = ((frame + k * 20) % 40) / 40;
                return <circle key={k} cx={x} cy={y} r={node * (1 + ph * (isNew ? 1.2 : 0.6))} fill="none" stroke={col} strokeWidth={3} opacity={(1 - ph) * (isNew ? 0.9 : 0.5)} />;
              })}
            <circle cx={x} cy={y} r={node * (1 + emph * 0.25)} fill="#0f172a" stroke={col} strokeWidth={4} />
            <text x={x} y={y + node * 0.36} fontSize={node * 1.0 * (1 + emph * 0.25)} textAnchor="middle">
              {d.icon}
            </text>
            <text x={x} y={y + node * 1.9 + emph * node * 0.3} fontSize={size * 0.022 * labelScale * (1 + emph * 0.3)} fontWeight={700} textAnchor="middle" fill={d.status === "known" ? COLORS.text : col}>
              {d.name[lang]}
            </text>
            {isNew && (
              <g transform={`translate(${x + node * 2.6} ${y})`}>
                <rect x={-size * 0.06} y={-size * 0.022} width={size * 0.12} height={size * 0.04} rx={size * 0.02} fill={COLORS.new} />
                <text y={size * 0.009} fontSize={size * 0.024} fontWeight={800} textAnchor="middle" fill="#fff">
                  🚨 {S[lang].new}
                </text>
              </g>
            )}
          </g>
        );
      })}

      <circle cx={c} cy={c} r={node * 2.6 * routerIn} fill="url(#glow)" />
      <g transform={`translate(${c} ${c}) scale(${routerIn})`}>
        <circle r={node * 1.35} fill="#312e81" stroke={COLORS.accent} strokeWidth={5} />
        <text y={node * 0.45} fontSize={node * 1.3} textAnchor="middle">
          {ROUTER.icon}
        </text>
        <text y={node * 2.3} fontSize={size * 0.028 * labelScale} fontWeight={800} textAnchor="middle" fill={COLORS.text}>
          {ROUTER.name}
        </text>
      </g>
    </svg>
  );
};
