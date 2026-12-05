'use client';

import type { ReactNode } from 'react';
import { SLIDE, type Point } from './layout';

export const LOGO_SIZE = 58;

export interface SlideTeam {
  slug: string;
  logoUrl: string | null;
}

/** "through December 3, 2026", or the snapshot's name for Selection Sunday rows. */
export function dateLine(season: number, isPre: boolean, through: string | null | undefined): string {
  if (isPre) return `Selection Sunday ${season}`;
  if (!through) return '';
  const [year, month, day] = through.split('-').map(Number);
  const date = new Date(year, month - 1, day);
  return `through ${date.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' })}`;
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
            data-x={points[i].x.toFixed(1)}
            data-y={points[i].y.toFixed(1)}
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
 * 1080x1350 slide in the Power 30 slide's look. Fixed over the whole window, which covers the site's
 * navigation and footer. `children` is the chart, in slide pixels.
 */
export default function SocialSlide({
  title,
  subtitle,
  credit,
  error,
  children,
}: {
  title: string;
  subtitle: string;
  credit?: string;
  error?: string | null;
  children: ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-[9999] overflow-auto bg-black">
      <div
        data-social-slide
        data-ready={children ? '1' : undefined}
        data-error={error || undefined}
        className="relative overflow-hidden bg-black text-white"
        style={{ width: SLIDE.width, height: SLIDE.height, fontFamily: 'var(--font-display)' }}
      >
        {/* the navigation logo, cropped to its mark */}
        <svg className="absolute" style={{ top: 36, left: 40 }} width={96} height={67} viewBox="587 370 357 250" aria-label="MacFax">
          <image href="/brand/macfax-logo-v4.png" width={1536} height={1024} />
        </svg>
        <h1
          className="absolute w-full text-center font-bold"
          style={{ top: 30, fontSize: 88, lineHeight: '110px', letterSpacing: 4 }}
        >
          {title}
        </h1>
        <div
          className="absolute w-full text-center"
          style={{ top: 146, fontSize: 26, fontWeight: 400, letterSpacing: 2, color: '#9aa0a6' }}
        >
          {subtitle}
        </div>
        <svg className="absolute left-0 top-0" width={SLIDE.width} height={SLIDE.height}>
          {children}
        </svg>
        {credit && (
          <div className="absolute" style={{ right: 30, bottom: 20, fontSize: 20, color: '#9aa0a6' }}>
            {credit}
          </div>
        )}
      </div>
    </div>
  );
}
