// Fake demo devices only (same as `wifiwho --demo`). No real network data.
export type Status = "known" | "unknown" | "new";
export type Lang = "en" | "id";

export interface FakeDevice {
  icon: string;
  name: { en: string; id: string };
  ip: string;
  status: Status;
  mbps: number;
}

export const ROUTER = { icon: "📡", name: "MikroTik-hAP", ip: "192.168.88.1" };

export const DEVICES: FakeDevice[] = [
  { icon: "💻", name: { en: "Arsya's laptop", id: "Laptop Arsya" }, ip: ".10", status: "known", mbps: 2.2 },
  { icon: "💻", name: { en: "Ayu-MacBook-Air", id: "Ayu-MacBook-Air" }, ip: ".11", status: "unknown", mbps: 5.0 },
  { icon: "📱", name: { en: "Mom's phone", id: "HP Mama" }, ip: ".21", status: "known", mbps: 1.5 },
  { icon: "📱", name: { en: "iPhone", id: "iPhone" }, ip: ".22", status: "unknown", mbps: 7.3 },
  { icon: "📱", name: { en: "Little bro's phone", id: "HP Adik" }, ip: ".23", status: "known", mbps: 1.0 },
  { icon: "📺", name: { en: "Living room TV", id: "TV Ruang Tamu" }, ip: ".30", status: "known", mbps: 21.2 },
  { icon: "📱", name: { en: "Phone", id: "HP" }, ip: ".66", status: "new", mbps: 26.0 },
  { icon: "🎬", name: { en: "Chromecast", id: "Chromecast" }, ip: ".31", status: "unknown", mbps: 0 },
  { icon: "🎮", name: { en: "PS5-Kamar", id: "PS5-Kamar" }, ip: ".77", status: "unknown", mbps: 11.6 },
  { icon: "💡", name: { en: "Porch light", id: "Lampu Teras" }, ip: ".40", status: "known", mbps: 0 },
  { icon: "📷", name: { en: "Front camera", id: "CCTV Depan" }, ip: ".41", status: "known", mbps: 0.9 },
  { icon: "🖨️", name: { en: "EPSON-L3250", id: "EPSON-L3250" }, ip: ".50", status: "unknown", mbps: 0 },
];

export const COLORS = {
  bg1: "#070b18",
  bg2: "#1e1b4b",
  text: "#e2e8f0",
  muted: "#94a3b8",
  accent: "#818cf8",
  cyan: "#22d3ee",
  known: "#22c55e",
  unknown: "#facc15",
  new: "#f43f5e",
};

export const statusColor = (s: Status) => (s === "known" ? COLORS.known : s === "new" ? COLORS.new : COLORS.unknown);

export const FONT = "Inter, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif";
export const MONO = "'JetBrains Mono', 'DejaVu Sans Mono', Menlo, Consolas, monospace";
