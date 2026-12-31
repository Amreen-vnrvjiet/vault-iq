"use client";

import { useEffect, useId, useRef, type PointerEvent } from "react";

export function HolographicShield({ compact = false }: { compact?: boolean }) {
  const stage = useRef<HTMLDivElement>(null);
  const frame = useRef<number | null>(null);
  const point = useRef({ x: 0, y: 0 });
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const edge = "shield-edge-" + id;
  const glass = "shield-glass-" + id;
  const clip = "shield-clip-" + id;
  const glow = "shield-glow-" + id;
  const light = "shield-light-" + id;
  const outline = "M220 27 Q258 49 311 60 L305 139 Q300 207 220 260 Q140 207 135 139 L129 60 Q182 49 220 27Z";

  useEffect(() => () => {
    if (frame.current !== null) cancelAnimationFrame(frame.current);
  }, []);

  function move(event: PointerEvent<HTMLDivElement>) {
    if (compact || event.pointerType !== "mouse" || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const bounds = event.currentTarget.getBoundingClientRect();
    if (!bounds.width || !bounds.height) return;
    point.current = {
      x: Math.max(-1, Math.min(1, (event.clientX - bounds.left) / bounds.width * 2 - 1)),
      y: Math.max(-1, Math.min(1, (event.clientY - bounds.top) / bounds.height * 2 - 1)),
    };
    if (frame.current !== null) return;
    frame.current = requestAnimationFrame(() => {
      frame.current = null;
      const element = stage.current;
      if (!element) return;
      element.style.setProperty("--shield-rx", -point.current.y * 13 + "deg");
      element.style.setProperty("--shield-ry", point.current.x * 17 + "deg");
      element.style.setProperty("--shield-px", point.current.x * 7 + "px");
      element.style.setProperty("--shield-py", point.current.y * 5 + "px");
    });
  }

  function reset() {
    if (frame.current !== null) {
      cancelAnimationFrame(frame.current);
      frame.current = null;
    }
    point.current = { x: 0, y: 0 };
    const element = stage.current;
    if (!element) return;
    for (const property of ["--shield-rx", "--shield-ry", "--shield-px", "--shield-py"]) {
      element.style.removeProperty(property);
    }
  }

  return (
    <div ref={stage} className={compact ? "hologram-stage hologram-compact" : "hologram-stage"}
      onPointerMove={move} onPointerLeave={reset} aria-hidden="true">
      <div className="hologram-float">
        <div className="hologram-tilt">
          <svg viewBox="0 0 440 305" className="block h-auto w-full">
            <defs>
              <linearGradient id={edge} x1="0" y1="0" x2="1" y2="1">
                <stop stopColor="#a5f6ff" />
                <stop offset=".38" stopColor="#38d5f5" />
                <stop offset=".72" stopColor="#8070ff" />
                <stop offset="1" stopColor="#d29aff" />
              </linearGradient>
              <linearGradient id={glass} x1="0" y1="0" x2="1" y2="1">
                <stop stopColor="#146b91" stopOpacity=".78" />
                <stop offset=".48" stopColor="#132b4c" stopOpacity=".88" />
                <stop offset="1" stopColor="#52358c" stopOpacity=".76" />
              </linearGradient>
              <linearGradient id={light}>
                <stop stopColor="#b2f6ff" stopOpacity="0" />
                <stop offset=".5" stopColor="#b2f6ff" stopOpacity=".28" />
                <stop offset="1" stopColor="#b2f6ff" stopOpacity="0" />
              </linearGradient>
              <clipPath id={clip}><path d={outline} /></clipPath>
              <filter id={glow} x="-40%" y="-40%" width="180%" height="180%">
                <feGaussianBlur stdDeviation="3" result="blur" />
                <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
              </filter>
            </defs>
            <ellipse cx="220" cy="282" rx="112" ry="13" fill="none" stroke="#38d5f5" strokeOpacity=".25" />
            <ellipse cx="220" cy="282" rx="76" ry="7" fill="#38d5f5" fillOpacity=".06" stroke="#a855f7" strokeOpacity=".3" />
            <g className="hologram-face">
              <path d={outline} transform="translate(9 8)" fill="#242856" stroke="#8268ed" strokeWidth="2" />
              <path d="M311 60 320 68 314 147 305 139 M220 260 229 268 Q309 215 314 147 L305 139"
                fill="#34326d" stroke="#9575ff" strokeWidth="1.2" />
              <path d={outline} fill={`url(#${glass})`} stroke={`url(#${edge})`} strokeWidth="3"
                filter={`url(#${glow})`} />
              <g clipPath={`url(#${clip})`}>
                <g stroke="#63dfff" strokeOpacity=".12" strokeWidth="1">
                  {Array.from({ length: 9 }, (_, index) => (
                    <path key={index} d={`M120 ${65 + index * 22} H320`} />
                  ))}
                  {Array.from({ length: 7 }, (_, index) => (
                    <path key={index} d={`M${140 + index * 27} 30 V270`} />
                  ))}
                </g>
                <rect className="hologram-reflection" x="80" y="0" width="70" height="320"
                  fill={`url(#${light})`} />
              </g>
              <path d="M220 45 Q253 63 292 72 L287 137 Q282 192 220 237 Q158 192 153 137 L148 72 Q187 63 220 45Z"
                fill="none" stroke={`url(#${edge})`} strokeOpacity=".58" strokeWidth="1.2" />
              <path d="M220 88 254 108 254 148 220 168 186 148 186 108Z M220 88 V128 M186 108 220 128 254 108 M220 128 V168"
                fill="#53dfff" fillOpacity=".06" stroke={`url(#${edge})`} strokeWidth="1.8" />
            </g>
          </svg>
        </div>
      </div>
    </div>
  );
}
