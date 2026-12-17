"use client";

import React, { useEffect, useRef, useState } from "react";

interface PlanetFeature {
  name: string;
  desc: string;
  radius: number;
  orbitRx: number;
  orbitRy: number;
  speed: number;
  angle: number;
  color: string;
  glow: string;
  tilt: number;
  ring?: boolean;
}

const FEATURES: PlanetFeature[] = [
  {
    name: "Smart Job Search",
    desc: "AI-matched roles tailored to your skills, experience, and career goals.",
    radius: 10,
    orbitRx: 92,
    orbitRy: 32,
    speed: 0.0085,
    angle: 0.4,
    color: "#38bdf8",
    glow: "rgba(56, 189, 248, 0.5)",
    tilt: -0.14,
  },
  {
    name: "AI Resume Builder",
    desc: "Craft clean, ATS-optimized resumes in minutes with guided AI.",
    radius: 12,
    orbitRx: 128,
    orbitRy: 46,
    speed: 0.0065,
    angle: 1.7,
    color: "#818cf8",
    glow: "rgba(129, 140, 248, 0.5)",
    tilt: 0.09,
  },
  {
    name: "Resume Customizer",
    desc: "Instantly tailor your resume keywords for every job description.",
    radius: 13.5,
    orbitRx: 165,
    orbitRy: 60,
    speed: 0.0052,
    angle: 2.9,
    color: "#34d399",
    glow: "rgba(52, 211, 153, 0.5)",
    tilt: -0.07,
  },
  {
    name: "Referral Outreach",
    desc: "Generate personalized outreach messages to land warm referrals.",
    radius: 11,
    orbitRx: 202,
    orbitRy: 74,
    speed: 0.0042,
    angle: 4.1,
    color: "#f472b6",
    glow: "rgba(244, 114, 182, 0.5)",
    tilt: 0.11,
  },
  {
    name: "Career Pilot",
    desc: "Your 360° AI career roadmap, skill-gap analysis, and next steps.",
    radius: 15,
    orbitRx: 242,
    orbitRy: 88,
    speed: 0.0033,
    angle: 5.3,
    color: "#a78bfa",
    glow: "rgba(167, 139, 250, 0.5)",
    tilt: -0.09,
    ring: true,
  },
  {
    name: "Mock Interview",
    desc: "Practice role-specific interviews with real-time AI feedback.",
    radius: 12,
    orbitRx: 280,
    orbitRy: 102,
    speed: 0.0026,
    angle: 0.95,
    color: "#fbbf24",
    glow: "rgba(251, 191, 36, 0.5)",
    tilt: 0.06,
  },
];

function shadeColor(hex: string, percent: number): string {
  const num = parseInt(hex.replace("#", ""), 16);
  const amt = Math.round(2.55 * percent);
  const R = Math.min(255, Math.max(0, (num >> 16) + amt));
  const G = Math.min(255, Math.max(0, ((num >> 8) & 0x00ff) + amt));
  const B = Math.min(255, Math.max(0, (num & 0x0000ff) + amt));
  return `rgb(${R}, ${G}, ${B})`;
}

export function SolarSystem3D() {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [hovered, setHovered] = useState<{
    feature: PlanetFeature;
    x: number;
    y: number;
  } | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const planets = FEATURES.map((f) => ({ ...f }));

    let width = 0;
    let height = 0;
    let mouseX = -9999;
    let mouseY = -9999;
    let targetPitch = 1;
    let currentPitch = 1;
    let targetRoll = 0;
    let currentRoll = 0;
    let time = 0;
    let animId = 0;
    let activePlanet: PlanetFeature | null = null;

    const resize = () => {
      const rect = container.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      width = rect.width;
      height = rect.height;
      canvas.width = width * dpr;
      canvas.height = height * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();
    window.addEventListener("resize", resize);

    const onMouseMove = (e: MouseEvent) => {
      const rect = canvas.getBoundingClientRect();
      mouseX = e.clientX - rect.left;
      mouseY = e.clientY - rect.top;
      const nx = (mouseX / (width || 1)) * 2 - 1;
      const ny = (mouseY / (height || 1)) * 2 - 1;
      targetRoll = nx * 0.22;
      targetPitch = 1 + ny * 0.35;
    };

    const onMouseLeave = () => {
      mouseX = -9999;
      mouseY = -9999;
      targetRoll = 0;
      targetPitch = 1;
      activePlanet = null;
      setHovered(null);
    };

    canvas.addEventListener("mousemove", onMouseMove);
    canvas.addEventListener("mouseleave", onMouseLeave);

    const draw = () => {
      ctx.clearRect(0, 0, width, height);

      const cx = width / 2;
      const cy = height / 2 - 18;
      const scale = Math.min(0.88, Math.max(0.5, width / 680));

      currentPitch += (targetPitch - currentPitch) * 0.08;
      currentRoll += (targetRoll - currentRoll) * 0.08;

      // Orbit rings
      for (const p of planets) {
        const isActive = activePlanet?.name === p.name;
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate(p.tilt + currentRoll);
        ctx.beginPath();
        ctx.ellipse(0, 0, p.orbitRx * scale, p.orbitRy * scale * currentPitch, 0, 0, Math.PI * 2);
        ctx.strokeStyle = isActive ? p.color : "rgba(255, 255, 255, 0.14)";
        ctx.lineWidth = isActive ? 1.5 : 1;
        ctx.stroke();
        ctx.restore();
      }

      // Compute 3D positions
      const renderItems: Array<
        | { type: "sun"; x: number; y: number; r: number; depth: number }
        | { type: "planet"; p: PlanetFeature; x: number; y: number; r: number; depth: number }
      > = planets.map((p) => {
        if (!activePlanet) {
          p.angle += p.speed;
        } else if (activePlanet.name !== p.name) {
          p.angle += p.speed * 0.12;
        }

        const rx = p.orbitRx * scale;
        const ry = p.orbitRy * scale * currentPitch;
        const lx = Math.cos(p.angle) * rx;
        const ly = Math.sin(p.angle) * ry;
        const totalTilt = p.tilt + currentRoll;
        const cosT = Math.cos(totalTilt);
        const sinT = Math.sin(totalTilt);
        const x = cx + lx * cosT - ly * sinT;
        const y = cy + lx * sinT + ly * cosT;
        const depth = Math.sin(p.angle);
        const r = p.radius * scale * (0.78 + (depth + 1) * 0.2);
        return { type: "planet", p, x, y, r, depth };
      });

      renderItems.push({
        type: "sun",
        x: cx + currentRoll * 18,
        y: cy + (currentPitch - 1) * 14,
        r: 38 * scale,
        depth: 0,
      });
      renderItems.sort((a, b) => a.depth - b.depth);

      // Hit-test front-to-back
      let found: { p: PlanetFeature; x: number; y: number; r: number } | null = null;
      for (let i = renderItems.length - 1; i >= 0; i--) {
        const item = renderItems[i];
        if (item.type === "planet") {
          if (Math.hypot(mouseX - item.x, mouseY - item.y) <= item.r + 12) {
            found = { p: item.p, x: item.x, y: item.y, r: item.r };
            break;
          }
        }
      }

      if (found) {
        if (activePlanet?.name !== found.p.name) {
          activePlanet = found.p;
        }
        setHovered({
          feature: found.p,
          x: Math.min(width - 235, Math.max(12, found.x + found.r + 14)),
          y: Math.min(height - 105, Math.max(12, found.y - 34)),
        });
      } else if (activePlanet) {
        activePlanet = null;
        setHovered(null);
      }

      const placedLabels: Array<{ x1: number; y1: number; x2: number; y2: number }> = [
        { x1: cx - 44 * scale, y1: cy - 44 * scale, x2: cx + 44 * scale, y2: cy + 44 * scale },
      ];

      // Render back-to-front
      for (const item of renderItems) {
        if (item.type === "sun") {
          const pulse = 1 + 0.04 * Math.sin(time * 0.04);
          const glow = ctx.createRadialGradient(
            item.x,
            item.y,
            item.r * 0.25,
            item.x,
            item.y,
            item.r * 2.5 * pulse
          );
          glow.addColorStop(0, "rgba(251, 191, 36, 0.65)");
          glow.addColorStop(0.45, "rgba(249, 115, 22, 0.22)");
          glow.addColorStop(1, "rgba(249, 115, 22, 0)");
          ctx.beginPath();
          ctx.arc(item.x, item.y, item.r * 2.5 * pulse, 0, Math.PI * 2);
          ctx.fillStyle = glow;
          ctx.fill();

          const sunGrad = ctx.createRadialGradient(
            item.x - item.r * 0.3,
            item.y - item.r * 0.3,
            item.r * 0.1,
            item.x,
            item.y,
            item.r
          );
          sunGrad.addColorStop(0, "#fde047");
          sunGrad.addColorStop(0.55, "#f59e0b");
          sunGrad.addColorStop(1, "#ea580c");
          ctx.beginPath();
          ctx.arc(item.x, item.y, item.r, 0, Math.PI * 2);
          ctx.fillStyle = sunGrad;
          ctx.fill();

          // Subtle rotating solar surface shimmer
          ctx.save();
          ctx.beginPath();
          ctx.arc(item.x, item.y, item.r, 0, Math.PI * 2);
          ctx.clip();
          const rot = time * 0.015;
          for (let i = 0; i < 3; i++) {
            const a = rot + (i * Math.PI * 2) / 3;
            const sx = item.x + Math.cos(a) * item.r * 0.42;
            const sy = item.y + Math.sin(a) * item.r * 0.25;
            const spot = ctx.createRadialGradient(sx, sy, 0, sx, sy, item.r * 0.45);
            spot.addColorStop(0, "rgba(254, 240, 138, 0.35)");
            spot.addColorStop(1, "rgba(254, 240, 138, 0)");
            ctx.fillStyle = spot;
            ctx.fillRect(item.x - item.r, item.y - item.r, item.r * 2, item.r * 2);
          }
          ctx.restore();
        } else {
          const { p, x, y, r } = item;
          const isHovered = activePlanet?.name === p.name;

          if (isHovered) {
            ctx.beginPath();
            ctx.arc(x, y, r + 8, 0, Math.PI * 2);
            ctx.fillStyle = p.glow;
            ctx.fill();
          }

          if (p.ring) {
            ctx.save();
            ctx.translate(x, y);
            ctx.rotate(-0.35);
            ctx.beginPath();
            ctx.ellipse(0, 0, r * 1.8, r * 0.55, 0, 0, Math.PI * 2);
            ctx.strokeStyle = "rgba(255, 255, 255, 0.5)";
            ctx.lineWidth = 1.5;
            ctx.stroke();
            ctx.restore();
          }

          const grad = ctx.createRadialGradient(
            x - r * 0.35,
            y - r * 0.35,
            r * 0.1,
            x,
            y,
            r
          );
          grad.addColorStop(0, shadeColor(p.color, 38));
          grad.addColorStop(0.65, p.color);
          grad.addColorStop(1, shadeColor(p.color, -48));

          ctx.beginPath();
          ctx.arc(x, y, r, 0, Math.PI * 2);
          ctx.fillStyle = grad;
          ctx.fill();

          const fontSize = Math.max(10, Math.round(11 * scale));
          ctx.font = `${isHovered ? "700" : "500"} ${fontSize}px system-ui, sans-serif`;
          const textW = ctx.measureText(p.name).width;
          const lx1 = x - textW / 2 - 4;
          const ly1 = y + r + 5;
          const lx2 = x + textW / 2 + 4;
          const ly2 = ly1 + fontSize + 4;

          const overlaps = placedLabels.some(
            (b) => !(lx2 < b.x1 || lx1 > b.x2 || ly2 < b.y1 || ly1 > b.y2)
          );

          if (isHovered || !overlaps) {
            placedLabels.push({ x1: lx1, y1: ly1, x2: lx2, y2: ly2 });
            ctx.textAlign = "center";
            ctx.textBaseline = "top";
            ctx.fillStyle = isHovered ? "#ffffff" : "rgba(255, 255, 255, 0.85)";
            ctx.fillText(p.name, x, y + r + 7);
          }
        }
      }

      time++;
      animId = requestAnimationFrame(draw);
    };

    animId = requestAnimationFrame(draw);

    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", resize);
      canvas.removeEventListener("mousemove", onMouseMove);
      canvas.removeEventListener("mouseleave", onMouseLeave);
    };
  }, []);

  return (
    <div className="w-full select-none flex flex-col pb-2 lg:pb-6">
      <div ref={containerRef} className="relative w-full h-[300px] sm:h-[320px] lg:h-[330px]">
        <canvas ref={canvasRef} className="w-full h-full block cursor-pointer" />
      </div>

      <div className="-mt-8 lg:mt-2 pb-2 lg:pb-8 flex justify-center lg:justify-end h-auto lg:h-[120px] items-start relative z-20">
        {hovered && (
          <div className="w-72 rounded-xl px-4 py-3 bg-zinc-900/90 border border-white/15 backdrop-blur-md shadow-2xl text-white flex flex-col justify-center transition-all duration-150">
            <div className="flex items-center gap-2 mb-1">
              <span
                className="w-2.5 h-2.5 rounded-full shrink-0"
                style={{ backgroundColor: hovered.feature.color }}
              />
              <span className="text-xs font-bold tracking-tight">
                {hovered.feature.name}
              </span>
            </div>
            <p className="text-[11px] leading-snug text-zinc-300">
              {hovered.feature.desc}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
