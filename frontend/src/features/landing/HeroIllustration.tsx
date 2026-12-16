/**
 * Car-on-a-lift illustration, redrawn as SVG from the Mufta.az architecture
 * deck so it stays sharp at any size. Decorative: the surrounding text
 * carries the meaning, so it is hidden from assistive technology.
 */
export function HeroIllustration() {
  const { t } = useTranslation();
  return (
    <svg
      viewBox="0 0 560 360"
      className="h-auto w-full"
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <radialGradient id="hero-glow" cx="50%" cy="55%" r="55%">
          <stop offset="0%" stopColor="#0ea5e9" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#0ea5e9" stopOpacity="0" />
        </radialGradient>
        <pattern id="hero-dots" width="22" height="22" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r="1.2" fill="#38bdf8" fillOpacity="0.12" />
        </pattern>
      </defs>

      <rect width="560" height="360" fill="url(#hero-dots)" />
      <ellipse cx="280" cy="220" rx="260" ry="150" fill="url(#hero-glow)" />

      {/* Crossed wrenches */}
      <g transform="translate(78 52)">
        <g transform="rotate(45 40 40)">
          <rect x="34" y="6" width="12" height="68" rx="6" fill="#38bdf8" />
          <circle cx="40" cy="6" r="14" fill="#38bdf8" />
          <circle cx="40" cy="-2" r="7" fill="#0f1b2d" />
          <circle cx="40" cy="74" r="14" fill="#38bdf8" />
          <circle cx="40" cy="82" r="7" fill="#0f1b2d" />
        </g>
        <g transform="rotate(-45 40 40)">
          <rect x="34" y="6" width="12" height="68" rx="6" fill="#dbe4f0" />
          <circle cx="40" cy="6" r="14" fill="#dbe4f0" />
          <circle cx="40" cy="-2" r="7" fill="#0f1b2d" />
          <circle cx="40" cy="74" r="14" fill="#dbe4f0" />
          <circle cx="40" cy="82" r="7" fill="#0f1b2d" />
        </g>
      </g>

      {/* Gears */}
      <Gear cx={462} cy={78} r={30} teeth={10} fill="#38bdf8" />
      <Gear cx={414} cy={116} r={17} teeth={8} fill="#0284c7" />

      {/* Lift */}
      <rect x="92" y="150" width="376" height="10" rx="5" fill="#22355a" />
      <rect x="102" y="160" width="14" height="150" rx="3" fill="#172640" />
      <rect x="444" y="160" width="14" height="150" rx="3" fill="#172640" />
      <rect x="102" y="160" width="14" height="5" fill="#0284c7" />
      <rect x="444" y="160" width="14" height="5" fill="#0284c7" />
      <rect x="60" y="306" width="440" height="7" rx="3.5" fill="#0284c7" />
      <rect x="64" y="313" width="432" height="12" rx="6" fill="#172640" />

      {/* Car body */}
      <path
        d="M128 262 L128 232 L148 222 L212 212 L258 180 L330 176 L372 198 L418 212 L430 228 L430 262 Z"
        fill="#38bdf8"
      />
      <rect x="128" y="246" width="302" height="20" fill="#0284c7" />
      <path d="M232 213 L264 187 L294 186 L294 213 Z" fill="#0f1b2d" />
      <path d="M302 186 L328 185 L360 213 L302 213 Z" fill="#0f1b2d" />
      <path d="M244 210 L262 194 L280 193 L262 210 Z" fill="#22355a" />
      <rect x="298" y="186" width="3" height="60" fill="#0284c7" />
      <rect x="274" y="226" width="16" height="4" rx="2" fill="#0284c7" />
      <rect x="318" y="226" width="16" height="4" rx="2" fill="#0284c7" />
      <rect x="124" y="236" width="8" height="12" rx="2" fill="#ef4444" />
      <path d="M404 230 L428 230 L430 240 L400 242 Z" fill="#fef3c7" />

      {/* Wheels */}
      <Wheel cx={184} cy={266} />
      <Wheel cx={376} cy={266} />

      {/* Price bubble */}
      <g transform="translate(250 104)">
        <rect width="112" height="34" rx="9" fill="#0f1b2d" stroke="#38bdf8" strokeWidth="2" />
        <path d="M50 34 L56 44 L62 34" fill="#0f1b2d" stroke="#38bdf8" strokeWidth="2" />
        <rect x="49" y="31" width="14" height="4" fill="#0f1b2d" />
        <text
          x="56"
          y="23"
          textAnchor="middle"
          fill="#f8fafc"
          fontSize="15"
          fontWeight="700"
          fontFamily="inherit"
        >
          {t("160 AZN")}
        </text>
      </g>
    </svg>
  );
}

function Wheel({ cx, cy }: { cx: number; cy: number }) {
  const spokes = [0, 72, 144, 216, 288];
  return (
    <g>
      <circle cx={cx} cy={cy} r={34} fill="#0a1322" />
      <circle cx={cx} cy={cy} r={21} fill="#9fb0c6" />
      {spokes.map((angle) => (
        <rect
          key={angle}
          x={cx - 2.5}
          y={cy - 19}
          width="5"
          height="19"
          fill="#5d6f88"
          transform={`rotate(${angle} ${cx} ${cy})`}
        />
      ))}
      <circle cx={cx} cy={cy} r={7} fill="#3b4b63" />
    </g>
  );
}

function Gear({
  cx,
  cy,
  r,
  teeth,
  fill,
}: {
  cx: number;
  cy: number;
  r: number;
  teeth: number;
  fill: string;
}) {
  const toothWidth = r * 0.42;
  const toothHeight = r * 0.38;
  return (
    <g>
      {Array.from({ length: teeth }, (_, i) => (
        <rect
          key={i}
          x={cx - toothWidth / 2}
          y={cy - r - toothHeight + 2}
          width={toothWidth}
          height={toothHeight}
          rx={2}
          fill={fill}
          transform={`rotate(${(360 / teeth) * i} ${cx} ${cy})`}
        />
      ))}
      <circle cx={cx} cy={cy} r={r} fill={fill} />
      <circle cx={cx} cy={cy} r={r * 0.45} fill="#0f1b2d" />
    </g>
  );
}
import { useTranslation } from "react-i18next";
