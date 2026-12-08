'use client';

import type { ReactNode } from 'react';
import { LOGO_SIZE, PLOT, SLIDE, scale, ticks, type Point } from './layout';

const HEADER_HEIGHT = 200;
const GRID = '#e5e7eb';
const INK = '#374151';

export interface SlideTeam {
  slug: string;
  logoUrl: string | null;
  /** The values plotted, exposed on the logo for render_viz's checks */
  values?: { x: number; y: number };
}

/** "through December 3, 2026", or the snapshot's name for Selection Sunday rows. */
export function dateLine(season: number, isPre: boolean, through: string | null | undefined): string {
  if (isPre) return `Selection Sunday ${season}`;
  if (!through) return '';
  const [year, month, day] = through.split('-').map(Number);
  const date = new Date(year, month - 1, day);
  return `through ${date.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' })}`;
}

/** Gridlines, tick numbers and axis titles. `x` and `y` are [value at left/top, value at right/bottom]. */
export function Axes({ x, y, xTitle, yTitle }: {
  x: [number, number];
  y: [number, number];
  xTitle: string;
  yTitle: string;
}) {
  const px = scale(x[0], x[1], PLOT.left, PLOT.right);
  const py = scale(y[0], y[1], PLOT.top, PLOT.bottom);
  const midX = (PLOT.left + PLOT.right) / 2;
  const midY = (PLOT.top + PLOT.bottom) / 2;
  return (
    <g fill={INK}>
      {ticks(Math.min(...x), Math.max(...x)).map((v) => (
        <g key={`x${v}`}>
          <line x1={px(v)} y1={PLOT.top} x2={px(v)} y2={PLOT.bottom} stroke={GRID} />
          <text data-text="tick" x={px(v)} y={PLOT.bottom + 28} textAnchor="middle" fontSize={20}>{v}</text>
        </g>
      ))}
      {ticks(Math.min(...y), Math.max(...y)).map((v) => (
        <g key={`y${v}`}>
          <line x1={PLOT.left} y1={py(v)} x2={PLOT.right} y2={py(v)} stroke={GRID} />
          <text data-text="tick" x={PLOT.left - 12} y={py(v) + 7} textAnchor="end" fontSize={20}>{v}</text>
        </g>
      ))}
      <rect x={PLOT.left} y={PLOT.top} width={PLOT.right - PLOT.left} height={PLOT.bottom - PLOT.top}
        fill="none" stroke={GRID} />
      <text data-text="axis" x={midX} y={PLOT.bottom + 66} textAnchor="middle" fontSize={24}>{xTitle}</text>
      <text data-text="axis" transform={`translate(40 ${midY}) rotate(-90)`} textAnchor="middle" fontSize={24}>
        {yTitle}
      </text>
    </g>
  );
}

/** Team logos, drawn worst first so the better team is on top where two meet. `teams` is best first. */
export function Logos({ teams, points }: { teams: SlideTeam[]; points: Point[] }) {
  return (
    <>
      {teams
        .map((team, i) => (
          <image
            key={team.slug}
            data-team={team.slug}
            data-rank={i + 1}
            data-x={team.values?.x}
            data-y={team.values?.y}
            href={team.logoUrl || `/social-logo/${team.slug}.png`}
            x={points[i].x - LOGO_SIZE / 2}
            y={points[i].y - LOGO_SIZE / 2}
            width={LOGO_SIZE}
            height={LOGO_SIZE}
          />
        ))
        .reverse()}
    </>
  );
}

/**
 * 1080x1350 slide: the Power 30 slide's black header over a white chart area. Fixed over the whole
 * window, which covers the site's navigation and footer. `children` is the chart, in slide pixels.
 */
export default function SocialSlide({
  title,
  subtitle,
  credit,
  error,
  children,
  body,
}: {
  title: string;
  subtitle: string;
  credit?: string;
  error?: string | null;
  /** Chart drawn in slide pixels (SVG) */
  children?: ReactNode;
  /** HTML content instead of a chart: fills the white area under the header */
  body?: ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-[9999] overflow-auto bg-white">
      <div
        data-social-slide
        data-ready={children || body ? '1' : undefined}
        data-error={error || undefined}
        className="relative overflow-hidden bg-white"
        style={{ width: SLIDE.width, height: SLIDE.height, fontFamily: 'var(--font-display)' }}
      >
        <div className="absolute left-0 top-0 w-full bg-black text-white" style={{ height: HEADER_HEIGHT }}>
          {/* the navigation logo, cropped to its mark */}
          <svg className="absolute" style={{ top: 36, left: 40 }} width={96} height={67} viewBox="587 370 357 250"
            aria-label="MacFax">
            <image href="/brand/macfax-logo-v4.png" width={1536} height={1024} />
          </svg>
          <h1
            data-text="title"
            className="absolute w-full text-center font-bold"
            style={{ top: 26, fontSize: 88, lineHeight: '110px', letterSpacing: 4 }}
          >
            {title}
          </h1>
          <div
            data-text="date"
            className="absolute w-full text-center"
            style={{ top: 142, fontSize: 26, fontWeight: 400, letterSpacing: 2, color: '#9aa0a6' }}
          >
            {subtitle}
          </div>
        </div>
        {children && (
          <svg className="absolute left-0 top-0" width={SLIDE.width} height={SLIDE.height}
            style={{ pointerEvents: 'none' }}>
            {children}
          </svg>
        )}
        {body && (
          <div className="absolute left-0" style={{ top: HEADER_HEIGHT, width: SLIDE.width,
            height: SLIDE.height - HEADER_HEIGHT }}>
            {body}
          </div>
        )}
        {credit && (
          <div data-text="credit" className="absolute" style={{ right: 30, bottom: 14, fontSize: 20, color: '#555' }}>
            {credit}
          </div>
        )}
      </div>
    </div>
  );
}
