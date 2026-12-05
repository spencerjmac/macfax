'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { TrapezoidData } from '@macfax/core/types';
import SocialSlide, { LOGO_SIZE, Logos, dateLine } from './SocialSlide';
import { PLOT, scale, spread, type Point } from './layout';
import type { SocialParams } from './useSocialMode';

const CONTENDERS = 50;

function insidePolygon(p: Point, polygon: Point[]): boolean {
  let inside = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const a = polygon[i];
    const b = polygon[j];
    if (a.y > p.y !== b.y > p.y && p.x < ((b.x - a.x) * (p.y - a.y)) / (b.y - a.y) + a.x) inside = !inside;
  }
  return inside;
}

function Chart({ data }: { data: TrapezoidData }) {
  const { trapezoid: t, teams } = data;
  const tempos = teams.map((team) => team.adj_tempo);
  const ems = teams.map((team) => team.adj_em);
  const inset = LOGO_SIZE / 2 + 4;
  const x = scale(
    Math.min(t.x_left_top, ...tempos), Math.max(t.x_right_top, ...tempos),
    PLOT.left + inset, PLOT.right - inset,
  );
  const y = scale(
    Math.min(t.y_bot, ...ems), Math.max(t.y_top, ...ems),
    PLOT.bottom - inset, PLOT.top + inset,
  );
  const polygon = [
    { x: x(t.x_left_top), y: y(t.y_top) },
    { x: x(t.x_right_top), y: y(t.y_top) },
    { x: x(t.x_right_bot), y: y(t.y_bot) },
    { x: x(t.x_left_bot), y: y(t.y_bot) },
  ];
  const points = spread(
    teams.map((team) => ({ x: x(team.adj_tempo), y: y(team.adj_em) })),
    LOGO_SIZE,
    (p) => String(insidePolygon(p, polygon)),
  );
  return (
    <>
      <polygon
        points={polygon.map((p) => `${p.x},${p.y}`).join(' ')}
        fill="rgba(255,107,107,0.12)"
        stroke="#ff6b6b"
        strokeWidth={4}
      />
      <Logos teams={teams.map((team) => ({ slug: team.team_slug, logoUrl: team.logo_url }))} points={points} />
    </>
  );
}

export default function TrapezoidSocial({ season, through }: SocialParams) {
  const [data, setData] = useState<TrapezoidData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getTrapezoid({ season, top: CONTENDERS }).then(setData).catch((e) => setError(String(e)));
  }, [season]);

  return (
    <SocialSlide
      title="THE TRAPEZOID"
      subtitle={data ? dateLine(data.meta.season, data.meta.is_pre_tournament, through ?? data.meta.through_date) : ''}
      credit="Trapezoid concept: Ryan Hammer"
      error={error}
    >
      {data && <Chart data={data} />}
    </SocialSlide>
  );
}
